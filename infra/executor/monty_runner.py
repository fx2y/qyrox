"""MontyExecutor: restricted code sandbox with host-function-only access.

Design:
- Exposes only HOST_FUNCS (tool, blob_get, emit, budget) as async shims.
- Blocks all import statements via AST inspection (needs_ptc → fallback).
- Optional AST-based typecheck preflight (monty_typecheck=True in settings).
- No fs/env/net access outside host funcs: minimal __builtins__, no importlib.
- Falls back to PTCExecutor if code contains imports (detected at plan time by selector).

Tradeoffs:
- Sandbox is in-process exec(); stronger OCI isolation is C5 scope.
- Typecheck is AST-parse + import-check only; not full type inference.
"""

from __future__ import annotations

import ast
import json
import traceback
from typing import Any

from contracts.codec import pack_contract, parse_contract
from contracts.errors import Blame, Err, Kind
from contracts.execution import (
    CODE_PLAN_ID,
    Budget,
    CodePlan,
    ExecCtx,
    ExecResult,
    Usage,
)
from contracts.plan_ir import NodeRef, PlanIR
from infra.executor.host_funcs import HOST_FUNCS, call_host
from runtime.execution.budget import add_usage, check_budget
from runtime.execution.plan import topo_sort

# Safe builtins: no open/exec/import/eval/__import__ access
_SAFE_BUILTINS: dict[str, object] = {
    "print": print,
    "len": len,
    "range": range,
    "list": list,
    "dict": dict,
    "tuple": tuple,
    "str": str,
    "int": int,
    "float": float,
    "bool": bool,
    "None": None,
    "True": True,
    "False": False,
    "abs": abs,
    "min": min,
    "max": max,
    "sum": sum,
    "sorted": sorted,
    "enumerate": enumerate,
    "zip": zip,
    "map": map,
    "filter": filter,
    "isinstance": isinstance,
    "hasattr": hasattr,
    "getattr": getattr,
}


def _has_imports(code: str) -> bool:
    """AST-inspect: True if code contains any import/from-import statement."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return False  # syntax errors handled at exec time
    return any(isinstance(n, (ast.Import, ast.ImportFrom)) for n in ast.walk(tree))


def _typecheck(code: str) -> Err | None:
    """AST-based preflight: parse + check for forbidden constructs.

    Returns Err(VALIDATION) on syntax error or forbidden construct.
    Forbidden: import statements, __import__, exec, eval, open, os, sys.
    """
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return Err(
            kind=Kind.VALIDATION,
            retryable=False,
            blame=Blame.USER,
            msg=f"monty typecheck: syntax error: {exc}",
        )

    _FORBIDDEN_NAMES = frozenset({"__import__", "exec", "eval", "open", "os", "sys", "importlib"})
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            return Err(
                kind=Kind.VALIDATION,
                retryable=False,
                blame=Blame.USER,
                msg="monty typecheck: import statement not allowed in Monty sandbox (use PTC fallback)",
            )
        if isinstance(node, ast.Name) and node.id in _FORBIDDEN_NAMES:
            return Err(
                kind=Kind.VALIDATION,
                retryable=False,
                blame=Blame.USER,
                msg=f"monty typecheck: forbidden name {node.id!r} not allowed in Monty sandbox",
            )
    return None


def _make_host_shim(name: str, impl: dict[str, Any]) -> Any:
    """Return async callable shim for a host function."""

    async def shim(**kwargs: object) -> dict[str, object]:
        result = await call_host(name, dict(kwargs), impl)
        if isinstance(result, Err):
            raise RuntimeError(f"host func {name!r} err: {result.msg}")
        return result

    shim.__name__ = f"host_{name}"
    return shim


def _build_namespace(impl: dict[str, Any]) -> dict[str, Any]:
    """Sandbox namespace: only host func shims + safe builtins. No stdlib."""
    ns: dict[str, Any] = {"__builtins__": _SAFE_BUILTINS}
    for name in HOST_FUNCS:
        if name in impl:
            ns[name] = _make_host_shim(name, impl)
    return ns


class MontyExecutor:
    """Restricted code sandbox implementing runtime Executor protocol.

    bridge: ToolBridge port — backs the 'tool' host function.
    artifact_store: ArtifactStore port — backs 'blob_get' host function.
    run_typecheck: if True, runs AST preflight before exec.
    """

    def __init__(
        self,
        bridge: Any,  # ToolBridge protocol
        artifact_store: Any,  # ArtifactStore protocol
        run_typecheck: bool = False,
    ) -> None:
        self._bridge = bridge
        self._artifact_store = artifact_store
        self._run_typecheck = run_typecheck

    def _make_impl(
        self,
        run_id: str,
        *,
        budget_limit: Budget,
        base_usage: Usage,
    ) -> tuple[dict[str, Any], Any]:
        """Build host function implementation map for this run."""
        bridge = self._bridge
        store = self._artifact_store
        local_usage = Usage()

        def _charge(delta: Usage, where: str) -> None:
            nonlocal local_usage
            next_local = add_usage(local_usage, delta)
            candidate = add_usage(base_usage, next_local)
            if breach := check_budget(budget_limit, candidate, where):
                raise RuntimeError(breach.as_err().msg)
            local_usage = next_local

        async def tool(name: str, args: dict[str, object]) -> dict[str, object]:
            result = await bridge.call(name, args)
            bytes_out = len(json.dumps(result, default=str))
            _charge(Usage(tool_calls=1, tool_bytes=bytes_out), "monty.tool")
            return result

        async def blob_get(uri: str) -> dict[str, object]:
            try:
                result = await store.get_artifact(run_id, uri)
                return {"uri": uri, "data": result}
            except Exception as exc:
                return {"uri": uri, "err": str(exc)}

        async def emit(event: dict[str, object]) -> dict[str, object]:
            return {"emitted": True, "event": event}

        async def budget_fn() -> dict[str, object]:
            candidate = add_usage(base_usage, local_usage)
            breach = check_budget(budget_limit, candidate, "monty.budget")
            return {
                "ok": breach is None,
                "used": pack_contract(candidate),
                "limit": pack_contract(budget_limit),
                "breach": pack_contract(breach) if breach is not None else None,
            }

        return {"tool": tool, "blob_get": blob_get, "emit": emit, "budget": budget_fn}, (
            lambda: local_usage
        )

    async def execute(self, plan: PlanIR, ctx: ExecCtx) -> ExecResult:
        """Execute CODE nodes in topo order with host-func-only sandbox.

        Skips non-code nodes. Returns typed ExecResult.
        """
        usage = Usage()
        node_outputs: dict[str, object] = {}
        overall_err: Err | None = None

        for node in topo_sort(plan.nodes):
            if node.kind != "code":
                continue

            next_usage = add_usage(usage, Usage(steps=1))
            if breach := check_budget(ctx.budget, next_usage, "monty.node"):
                overall_err = breach.as_err()
                break
            usage = next_usage

            try:
                code_plan = parse_contract(CodePlan, node.payload)
            except Exception as exc:
                overall_err = Err(
                    kind=Kind.VALIDATION,
                    retryable=False,
                    blame=Blame.USER,
                    msg=f"invalid code payload for node={node.id}: {exc}",
                )
                node_outputs[node.id] = pack_contract(overall_err)
                break

            impl, usage_getter = self._make_impl(
                ctx.run_id,
                budget_limit=ctx.budget,
                base_usage=usage,
            )
            exec_err = await self._run_code(code_plan.code, ctx.run_id, node.id, impl)
            usage = add_usage(usage, usage_getter())

            if exec_err is not None:
                overall_err = exec_err
                node_outputs[node.id] = pack_contract(exec_err)
                break
            else:
                ref = NodeRef(
                    node_id=node.id,
                    schema_id=CODE_PLAN_ID,
                    blob_uri=f"inline:monty:{ctx.run_id}:{node.id}",
                )
                node_outputs[node.id] = pack_contract(ref)

        return ExecResult(
            run_id=ctx.run_id,
            node_outputs=node_outputs,
            usage=usage,
            err=overall_err,
        )

    async def _run_code(
        self, code: str, run_id: str, node_id_str: str, impl: dict[str, Any]
    ) -> Err | None:
        """Execute code in restricted namespace. Return Err on failure, None on success."""
        if self._run_typecheck:
            err = _typecheck(code)
            if err is not None:
                return err

        ns = _build_namespace(impl)
        indented = "\n".join("    " + line for line in code.splitlines())
        wrapped = f"async def __monty_exec__():\n{indented}\n"

        try:
            compiled = compile(wrapped, f"<monty:{run_id}:{node_id_str}>", "exec")
            exec(compiled, ns)
            await ns["__monty_exec__"]()
            return None
        except SyntaxError as exc:
            return Err(
                kind=Kind.VALIDATION,
                retryable=False,
                blame=Blame.USER,
                msg=f"monty syntax error: {exc}",
            )
        except RuntimeError as exc:
            msg = str(exc)
            if "budget." in msg:
                return Err(
                    kind=Kind.VALIDATION,
                    retryable=False,
                    blame=Blame.USER,
                    msg=msg,
                )
            return Err(
                kind=Kind.UNKNOWN,
                retryable=True,
                blame=Blame.SYS,
                msg=f"monty exec error: {msg}",
            )
        except Exception:
            return Err(
                kind=Kind.UNKNOWN,
                retryable=True,
                blame=Blame.SYS,
                msg=f"monty exec error: {traceback.format_exc(limit=3)}",
            )
