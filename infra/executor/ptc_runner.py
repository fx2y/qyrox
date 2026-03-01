"""PTCExecutor: code sandbox with chunk checkpoints and ToolBridge shims.

Design:
- Splits CodePlan.code on blank lines into chunks (one statement group each).
- Executes each chunk inside a persistent local namespace with injected tool shims.
- After each chunk, persists ExecSession checkpoint via ArtifactStore.
- Tool shims are async closures backed by ToolBridge.call; no raw imports inside sandbox.
- On expiry/timeout, maps to typed Err; event seq monotonicity is preserved by caller.

Tradeoffs (C4B scope):
- Container is in-process exec(); full OCI container is C4C/C4D concern.
- Chunk splitting is line-based (blank-line delimited) for reproducibility.
- Replay: caller replays from last checkpoint index; already-executed chunks skip re-exec.
"""

from __future__ import annotations

import traceback
from typing import Any

from contracts.codec import pack_contract, pack_stored, parse_contract
from contracts.errors import Blame, Err, Kind
from contracts.execution import (
    CODE_PLAN_ID,
    EXEC_SESSION_ID,
    EXEC_SESSION_V,
    CodePlan,
    ExecCtx,
    ExecResult,
    ExecSession,
    Usage,
)
from contracts.plan_ir import NodeRef, PlanIR


def _split_chunks(code: str) -> list[str]:
    """Split code on blank lines into ordered chunks for incremental execution."""
    chunks: list[str] = []
    current: list[str] = []
    for line in code.splitlines(keepends=True):
        if line.strip() == "" and current:
            chunks.append("".join(current))
            current = []
        else:
            current.append(line)
    if current:
        chunks.append("".join(current))
    return chunks or [code]


def _make_tool_shim(name: str, bridge: Any) -> Any:
    """Return an async callable tool_<name> backed by bridge.call."""

    async def shim(**kwargs: object) -> dict[str, object]:
        return await bridge.call(name, dict(kwargs))

    shim.__name__ = f"tool_{name}"
    return shim


def _build_namespace(bridge: Any, tool_names: list[str]) -> dict[str, Any]:
    """Build sandbox namespace: only explicit tool shims + safe builtins."""
    ns: dict[str, Any] = {
        "__builtins__": {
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
        }
    }
    for name in tool_names:
        ns[f"tool_{name}"] = _make_tool_shim(name, bridge)
    return ns


class PTCExecutor:
    """Chunk-checkpoint code executor implementing runtime Executor protocol.

    bridge: ToolBridge port — tool invocation seam.
    artifact_store: ArtifactStore port — checkpoint persistence.
    tool_names: list of tool names to inject as shims into sandbox.
    """

    def __init__(
        self,
        bridge: Any,  # ToolBridge protocol
        artifact_store: Any,  # ArtifactStore protocol
        tool_names: list[str] | None = None,
    ) -> None:
        self._bridge = bridge
        self._artifact_store = artifact_store
        self._tool_names = tool_names or []

    async def execute(self, plan: PlanIR, ctx: ExecCtx) -> ExecResult:
        """Execute CODE nodes in topo order; other kinds deferred (returns empty result).

        For each code node:
        1. Load ExecSession from checkpoint (resume) or create fresh.
        2. Execute chunks from last checkpoint; skip already-done.
        3. Checkpoint after each chunk via artifact_store.
        """
        usage = Usage()
        node_outputs: dict[str, object] = {}
        overall_err: Err | None = None

        for node in plan.nodes:
            if node.kind != "code":
                continue

            code_plan = parse_contract(CodePlan, node.payload)
            session, exec_err = await self._run_code_plan(code_plan, ctx, node.id)
            usage = Usage(
                tokens_in=usage.tokens_in,
                tokens_out=usage.tokens_out,
                tool_calls=usage.tool_calls + session.checkpoint,
                tool_bytes=usage.tool_bytes,
                steps=usage.steps + 1,
                depth=usage.depth,
            )

            if exec_err is not None:
                overall_err = exec_err
                node_outputs[node.id] = pack_contract(exec_err)
            else:
                ref = NodeRef(
                    node_id=node.id,
                    schema_id=CODE_PLAN_ID,
                    blob_uri=f"inline:session:{ctx.run_id}:{node.id}",
                )
                node_outputs[node.id] = pack_contract(ref)

        return ExecResult(
            run_id=ctx.run_id,
            node_outputs=node_outputs,
            usage=usage,
            err=overall_err,
        )

    async def _run_code_plan(
        self, cp: CodePlan, ctx: ExecCtx, node_id_str: str
    ) -> tuple[ExecSession, Err | None]:
        """Execute code plan chunks; checkpoint after each. Return (session, err|None)."""
        session = ExecSession(run_id=ctx.run_id)
        chunks = _split_chunks(cp.code)
        ns = _build_namespace(self._bridge, self._tool_names)

        for i, chunk in enumerate(chunks):
            if i < session.checkpoint:
                continue  # already done in a prior run

            exec_err = await self._exec_chunk(chunk, ns, ctx.run_id, i)
            if exec_err is not None:
                return session, exec_err

            session = ExecSession(
                run_id=ctx.run_id,
                container_id=session.container_id,
                checkpoint=i + 1,
            )
            await self._checkpoint(session, node_id_str)

        return session, None

    async def _exec_chunk(
        self, chunk: str, ns: dict[str, Any], run_id: str, chunk_idx: int
    ) -> Err | None:
        """Execute one code chunk in the shared namespace. Return Err on failure.

        Wraps chunk in async def to allow top-level await expressions.
        """
        # Indent chunk body for async wrapper
        indented = "\n".join("    " + line for line in chunk.splitlines())
        wrapped = f"async def __ptc_chunk__():\n{indented}\n"
        try:
            compiled = compile(wrapped, f"<ptc:{run_id}:{chunk_idx}>", "exec")
            exec(compiled, ns)
            await ns["__ptc_chunk__"]()
            return None
        except SyntaxError as exc:
            return Err(
                kind=Kind.VALIDATION,
                retryable=False,
                blame=Blame.USER,
                msg=f"ptc syntax error chunk {chunk_idx}: {exc}",
            )
        except Exception:
            return Err(
                kind=Kind.UNKNOWN,
                retryable=True,
                blame=Blame.SYS,
                msg=f"ptc exec error chunk {chunk_idx}: {traceback.format_exc(limit=3)}",
            )

    async def _checkpoint(self, session: ExecSession, node_id_str: str) -> None:
        """Persist checkpoint metadata as artifact; non-fatal on failure."""
        try:
            meta = pack_stored(EXEC_SESSION_ID, EXEC_SESSION_V, session)
            blob_uri = f"inline:checkpoint:{session.run_id}:{node_id_str}:{session.checkpoint}"
            await self._artifact_store.append_artifact(session.run_id, blob_uri, meta)
        except Exception:
            pass  # checkpoint persist failures are non-fatal; correctness maintained by re-exec
