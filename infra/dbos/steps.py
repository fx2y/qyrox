"""DBOS step adapters: every side-effectful operation in one @DBOS.step function.

Steps accept only serializable primitives; create their own sessions via _ctx.
Return values are primitive dicts (JSON-safe) for DBOS checkpointing.

Idempotency: DB inserts use ON CONFLICT DO NOTHING (step_idx/seq are unique PKs).
"""

from __future__ import annotations

import json
import re
import time
import uuid
from datetime import UTC, datetime

from dbos import DBOS
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from contracts.agent import RunOutput
from contracts.base import StoredEnvelope
from contracts.codec import pack_contract, pack_stored, parse_contract
from contracts.errors import Blame, Err, Kind
from contracts.events import EventEnvelope
from contracts.execution import Budget, CodePlan, ExecCtx, ExecResult, Usage
from contracts.model_call import MODEL_CALL_ID, MODEL_CALL_V, ModelCallRecord
from contracts.run import RunStatus
from contracts.step import (
    IO_FREEZE_ID,
    IO_FREEZE_V,
    STEP_SPEC_ID,
    STEP_SPEC_V,
    StepKind,
    StepOutput,
    StepSpec,
)
from contracts.tool_call import TOOL_CALL_ID, TOOL_CALL_V, ToolCallRecord
from infra.db.models import ArtifactRow, EventRow, IoFreezeRow, RunRow, StepRow
from infra.dbos import _ctx
from infra.settings import get_settings
from runtime.execution.budget import check_budget, watermark_hits
from runtime.execution.freeze import call_key as _call_key

# ─── helpers ──────────────────────────────────────────────────────────────────


def _ts() -> float:
    return time.time()


def _pack_step_input(kind: StepKind, data: dict) -> dict:
    return pack_contract(pack_stored(STEP_SPEC_ID, STEP_SPEC_V, StepSpec(kind=kind, data=data)))


def _pack_step_output(data: dict, err: Err | None = None) -> dict:
    return pack_contract(pack_stored(STEP_SPEC_ID, STEP_SPEC_V, StepOutput(data=data, err=err)))


def _budget_from_settings() -> Budget:
    s = get_settings()
    return Budget(
        tokens=s.budget_tokens,
        steps=s.budget_steps,
        tool_calls=s.budget_tool_calls,
        bytes=s.budget_bytes,
        depth=s.budget_depth,
        subcalls=s.budget_subcalls,
    )


def _extract_code_plan(answer: str | None) -> CodePlan | None:
    """Best-effort code-plan extraction from fenced python answer blocks."""
    if not answer or "```python" not in answer:
        return None
    start = answer.find("```python")
    if start < 0:
        return None
    start += len("```python")
    end = answer.find("```", start)
    if end < 0:
        return None
    code = answer[start:end].strip()
    if not code:
        return None
    return CodePlan(code=code)


def _infer_tool_names(code: str) -> list[str]:
    names = sorted(set(re.findall(r"\btool_([A-Za-z_][A-Za-z0-9_]*)\b", code)))
    return [n for n in names if n]


async def _insert_step_row(
    session,
    *,
    run_id: str,
    step_idx: int,
    kind: StepKind,
    input_env: dict,
    output_env: dict | None,
) -> None:
    now = datetime.now(UTC)
    stmt = (
        pg_insert(StepRow)
        .values(
            run_id=run_id,
            step_idx=step_idx,
            kind=kind,
            input=input_env,
            output=output_env,
            started_at=now,
            ended_at=now if output_env is not None else None,
        )
        .on_conflict_do_nothing()
    )
    await session.execute(stmt)


async def _find_existing_event_seq(session, run_id: str, ev_type: str, payload: dict) -> int | None:
    """Return existing seq for semantically identical event (type+payload), else None.

    Uses SQL JSONB containment (@>) to filter by type+payload in one indexed query.
    Requires GIN index on event(ev) for O(1) hot-path performance.
    """
    from sqlalchemy.dialects.postgresql import JSONB as _JSONB

    needle = {"type": ev_type, "payload": payload}
    result = await session.execute(
        select(EventRow.seq).where(
            EventRow.run_id == run_id,
            EventRow.ev.cast(_JSONB).op("@>")(needle),
        )
    )
    row = result.scalar_one_or_none()
    return row


async def _next_seq(session, run_id: str) -> int:
    result = await session.execute(select(func.max(EventRow.seq)).where(EventRow.run_id == run_id))
    max_seq = result.scalar_one_or_none()
    return 0 if max_seq is None else max_seq + 1


async def _append_event_row(session, run_id: str, ev_type: str, payload: dict) -> int:
    existing_seq = await _find_existing_event_seq(session, run_id, ev_type, payload)
    if existing_seq is not None:
        return existing_seq

    seq = await _next_seq(session, run_id)
    ev = EventEnvelope(seq=seq, type=ev_type, ts=_ts(), run_id=run_id, payload=payload)
    stmt = (
        pg_insert(EventRow)
        .values(run_id=run_id, seq=seq, ev=pack_contract(ev))
        .on_conflict_do_nothing()
    )
    await session.execute(stmt)
    return seq


# ─── run lifecycle steps ───────────────────────────────────────────────────────


@DBOS.step()
async def step_set_run_running(run_id: str) -> None:
    """Mark run RUNNING + append run.started event. Idempotent via ON CONFLICT DO NOTHING."""
    async with _ctx.session_ctx() as s:
        await s.execute(
            update(RunRow).where(RunRow.run_id == run_id).values(status=RunStatus.RUNNING)
        )
        await _append_event_row(s, run_id, "run.started", {"status": "RUNNING"})


@DBOS.step()
async def step_set_run_terminal(run_id: str, status: str, ev_type: str) -> None:
    """Set terminal run status + append terminal event. Idempotent via ON CONFLICT DO NOTHING."""
    async with _ctx.session_ctx() as s:
        await s.execute(update(RunRow).where(RunRow.run_id == run_id).values(status=status))
        await _append_event_row(s, run_id, ev_type, {"status": status})


# ─── step ledger steps ─────────────────────────────────────────────────────────


@DBOS.step()
async def step_record_normalize(run_id: str, step_idx: int, user_text: str) -> str:
    """Record normalize step row; returns normalized user_text (identity for now)."""
    async with _ctx.session_ctx() as s:
        in_dict = _pack_step_input(StepKind.NORMALIZE, {"user_text": user_text})
        out_dict = _pack_step_output({"user_text": user_text})
        await _insert_step_row(
            s,
            run_id=run_id,
            step_idx=step_idx,
            kind=StepKind.NORMALIZE,
            input_env=in_dict,
            output_env=out_dict,
        )
        await _append_event_row(s, run_id, "step.done", {"step_idx": step_idx, "kind": "normalize"})
    return user_text


@DBOS.step()
async def step_record_finalize(run_id: str, step_idx: int, result_json: str) -> None:
    """Record finalize step row. result_json is the serialized RunOutput|Err dict."""
    result_dict: dict = json.loads(result_json)
    is_err = "kind" in result_dict and "msg" in result_dict
    async with _ctx.session_ctx() as s:
        in_dict = _pack_step_input(StepKind.FINALIZE, {})
        out_dict = _pack_step_output(
            {} if is_err else result_dict,
            parse_contract(Err, result_dict) if is_err else None,
        )
        await _insert_step_row(
            s,
            run_id=run_id,
            step_idx=step_idx,
            kind=StepKind.FINALIZE,
            input_env=in_dict,
            output_env=out_dict,
        )
        await _append_event_row(s, run_id, "step.done", {"step_idx": step_idx, "kind": "finalize"})


# ─── model call step ───────────────────────────────────────────────────────────


@DBOS.step()
async def step_model_call(
    run_id: str,
    step_idx: int,
    user_text: str,
    model_id: str,
    freeze_mode: bool = False,
) -> str:
    """Durable model call step. Returns JSON: {answer, tool_calls, raw_json, err}.

    Checks io_freeze cache first. On cache miss: runs model, stores result, caches it.
    In freeze_mode: cache miss → returns Err instead of calling live provider.
    """
    from contracts.agent import AGENT_CONTRACT_ID, RUN_INPUT_V, RunInput
    from contracts.base import ContractMeta

    key = _call_key("model_call", {"user_text": user_text, "model_id": model_id})

    # Check freeze cache first
    async with _ctx.session_ctx() as s:
        cache_row = (
            await s.execute(
                select(IoFreezeRow).where(
                    IoFreezeRow.run_id == run_id,
                    IoFreezeRow.step_idx == step_idx,
                    IoFreezeRow.call_key == key,
                )
            )
        ).scalar_one_or_none()
        if cache_row is not None:
            cached: StoredEnvelope = parse_contract(StoredEnvelope, cache_row.output)
            return json.dumps(cached.body)

    if freeze_mode:
        err = Err(
            kind=Kind.DB,
            retryable=False,
            blame=Blame.SYS,
            msg="freeze_mode: no cached model output for this step",
        )
        # Return same {answer,tool_calls,raw_json,err} shape as live path so
        # run_workflow can uniformly branch on result["err"] without KeyError.
        return json.dumps(
            {"answer": None, "tool_calls": [], "raw_json": None, "err": pack_contract(err)}
        )

    # Live model call
    from infra.model.pydantic_ai_gateway import PydanticAIModelGateway

    _meta = ContractMeta(id=AGENT_CONTRACT_ID, v=RUN_INPUT_V)
    inp = RunInput(meta=_meta, run_id=run_id, user_text=user_text)
    gw = PydanticAIModelGateway(model_id=model_id, run_id=run_id)
    run_result = await gw.run_tracked(inp)

    result = run_result.output
    tool_calls_list = [
        {
            "tool_id": tc.tool_id,
            "in_payload": tc.in_payload,
            "out_payload": tc.out_payload,
            "err": pack_contract(tc.err) if tc.err else None,
        }
        for tc in run_result.tool_calls
    ]
    answer_text = result.answer if isinstance(result, RunOutput) else None
    code_plan = _extract_code_plan(answer_text)
    budget_limit = _budget_from_settings()
    usage_now = Usage(
        tokens_in=max(0, len(user_text) // 4),
        tokens_out=max(0, len(answer_text or "") // 4),
        tool_calls=len(tool_calls_list),
        tool_bytes=sum(
            len(json.dumps(tc["out_payload"], default=str))
            for tc in tool_calls_list
            if tc.get("out_payload") is not None
        ),
        steps=1,
    )
    if breach := check_budget(budget_limit, usage_now, "node.model"):
        result = breach.as_err()
        tool_calls_list = []
        code_plan = None

    is_err = isinstance(result, Err)
    result_dict: dict = {
        "answer": result.answer if isinstance(result, RunOutput) else None,
        "tool_calls": tool_calls_list,
        "raw_json": run_result.raw_json,
        "err": pack_contract(result) if isinstance(result, Err) else None,
        "code_plan": pack_contract(code_plan) if code_plan is not None else None,
    }

    # Record step row + artifact + cache freeze output
    async with _ctx.session_ctx() as s:
        in_dict = _pack_step_input(StepKind.MODEL_CALL, {"model_id": model_id})
        out_dict = _pack_step_output(
            {"answer": result.answer} if not is_err else {},
            result if is_err else None,
        )
        await _insert_step_row(
            s,
            run_id=run_id,
            step_idx=step_idx,
            kind=StepKind.MODEL_CALL,
            input_env=in_dict,
            output_env=out_dict,
        )

        # Model audit artifact
        record = ModelCallRecord(
            run_id=run_id,
            step_idx=step_idx,
            model_id=model_id,
            prompt=user_text,
            raw_json=run_result.raw_json,
            parsed=pack_contract(result) if not is_err else None,
            err=result if is_err else None,
        )
        meta_env = pack_stored(MODEL_CALL_ID, MODEL_CALL_V, record)
        artifact_id = str(uuid.uuid4())
        s.add(
            ArtifactRow(
                artifact_id=artifact_id,
                run_id=run_id,
                blob_uri=f"inline:{artifact_id}",
                meta=pack_contract(meta_env),
            )
        )

        # Store freeze cache
        freeze_env = pack_stored(
            IO_FREEZE_ID,
            IO_FREEZE_V,
            StoredEnvelope(schema_id="model_result", schema_v=1, body=result_dict),
        )
        stmt2 = (
            pg_insert(IoFreezeRow)
            .values(
                run_id=run_id,
                step_idx=step_idx,
                call_key=key,
                output=pack_contract(freeze_env),
            )
            .on_conflict_do_nothing()
        )
        await s.execute(stmt2)

        s_cfg = get_settings()
        for kind, used, limit in watermark_hits(
            budget_limit, usage_now, ratio=s_cfg.budget_watermark_ratio
        ):
            await _append_event_row(
                s,
                run_id,
                "budget.watermark",
                {
                    "where": "node.model",
                    "kind": kind,
                    "used": used,
                    "limit": limit,
                },
            )
        await _append_event_row(
            s, run_id, "step.done", {"step_idx": step_idx, "kind": "model_call"}
        )

    return json.dumps(result_dict)


# ─── tool call step ────────────────────────────────────────────────────────────


@DBOS.step()
async def step_record_tool_call(
    run_id: str,
    step_idx: int,
    tool_id: str,
    in_payload: str,
    out_payload: str | None,
    err_json: str | None,
) -> None:
    """Record a tool call step row and audit artifact. in_payload/out_payload are JSON strings."""
    in_dict = json.loads(in_payload)
    out_dict = json.loads(out_payload) if out_payload else None
    err = parse_contract(Err, json.loads(err_json)) if err_json else None

    record = ToolCallRecord(
        run_id=run_id,
        step_idx=step_idx,
        tool_id=tool_id,
        in_payload=in_dict,
        out_payload=out_dict,
        err=err,
    )
    meta_env = pack_stored(TOOL_CALL_ID, TOOL_CALL_V, record)

    tc_data = {"tool": tool_id, "in": in_dict, "out": out_dict or {}}
    async with _ctx.session_ctx() as s:
        in_env = _pack_step_input(StepKind.TOOL_CALL, {"tool_id": tool_id})
        out_env = _pack_step_output(tc_data, err)
        await _insert_step_row(
            s,
            run_id=run_id,
            step_idx=step_idx,
            kind=StepKind.TOOL_CALL,
            input_env=in_env,
            output_env=out_env,
        )

        artifact_id = str(uuid.uuid4())
        s.add(
            ArtifactRow(
                artifact_id=artifact_id,
                run_id=run_id,
                blob_uri=f"inline:{artifact_id}",
                meta=pack_contract(meta_env),
            )
        )
        await _append_event_row(s, run_id, "step.done", {"step_idx": step_idx, "kind": "tool_call"})


# ─── MCP call step ─────────────────────────────────────────────────────────────


@DBOS.step()
async def step_mcp_call(
    run_id: str,
    step_idx: int,
    server_name: str,
    tool_name: str,
    in_payload_json: str,
    out_payload_json: str | None,
    err_json: str | None,
) -> None:
    """Record an MCP tool call step row and audit artifact. Payloads are JSON strings.

    Idempotent via ON CONFLICT DO NOTHING on (run_id, step_idx).
    """
    from contracts.mcp_call import MCP_CALL_ID, MCP_CALL_V, McpCallRecord

    in_dict: dict[str, object] = json.loads(in_payload_json)
    out_dict: dict[str, object] | None = json.loads(out_payload_json) if out_payload_json else None
    err = parse_contract(Err, json.loads(err_json)) if err_json else None

    record = McpCallRecord(
        run_id=run_id,
        step_idx=step_idx,
        server_name=server_name,
        tool_name=tool_name,
        in_payload=in_dict,
        out_payload=out_dict,
        err=err,
    )
    meta_env = pack_stored(MCP_CALL_ID, MCP_CALL_V, record)
    mcp_data = {"server": server_name, "tool": tool_name, "in": in_dict, "out": out_dict or {}}

    async with _ctx.session_ctx() as s:
        in_env = _pack_step_input(StepKind.MCP_CALL, {"server": server_name, "tool": tool_name})
        out_env = _pack_step_output(mcp_data, err)
        await _insert_step_row(
            s,
            run_id=run_id,
            step_idx=step_idx,
            kind=StepKind.MCP_CALL,
            input_env=in_env,
            output_env=out_env,
        )

        artifact_id = str(uuid.uuid4())
        s.add(
            ArtifactRow(
                artifact_id=artifact_id,
                run_id=run_id,
                blob_uri=f"inline:{artifact_id}",
                meta=pack_contract(meta_env),
            )
        )
        await _append_event_row(s, run_id, "step.done", {"step_idx": step_idx, "kind": "mcp_call"})


@DBOS.step()
async def step_code_exec(
    run_id: str,
    step_idx: int,
    code_json: str,  # JSON-serialized CodePlan
    result_json: str | None = None,  # JSON-serialized ExecResult
    err_json: str | None = None,
    freeze_mode: bool = False,
) -> str:
    """Execute (optional) + record a CODE_EXEC step row + audit artifact."""
    from contracts.execution import CODE_PLAN_ID, CODE_PLAN_V
    from contracts.plan_ir import PlanIR, PlanNode, node_id
    from infra.executor.monty_runner import MontyExecutor
    from infra.executor.ptc_runner import PTCExecutor
    from infra.executor.selector import ExecutorSelector
    from infra.executor.tool_bridge import InfraToolBridge
    from infra.repos.artifact_repo import ArtifactRepo

    settings = get_settings()
    budget_limit = _budget_from_settings()
    code_plan = CodePlan(code="")

    try:
        code_plan = parse_contract(CodePlan, json.loads(code_json))
    except Exception as exc:
        fail_err = Err(
            kind=Kind.VALIDATION,
            retryable=False,
            blame=Blame.USER,
            msg=f"invalid code_json payload: {exc}",
        )
        exec_result = ExecResult(run_id=run_id, node_outputs={}, usage=Usage(), err=fail_err)
        result_json = json.dumps(pack_contract(exec_result))
        err_json = json.dumps(pack_contract(fail_err))

    backend_used = settings.executor_backend.lower()
    bridge: InfraToolBridge | None = None

    async with _ctx.session_ctx() as s:
        if result_json is None:
            artifact_repo = ArtifactRepo(s)
            bridge = InfraToolBridge(
                budget=budget_limit,
                watermark_ratio=settings.budget_watermark_ratio,
            )
            tool_names = _infer_tool_names(code_plan.code)
            ptc = PTCExecutor(bridge=bridge, artifact_store=artifact_repo, tool_names=tool_names)
            monty = MontyExecutor(
                bridge=bridge,
                artifact_store=artifact_repo,
                run_typecheck=settings.monty_typecheck,
            )
            selector = ExecutorSelector(monty=monty, ptc=ptc)

            code_payload = pack_contract(code_plan)
            code_node = PlanNode(
                id=node_id("code", (), code_payload),
                kind="code",
                deps=(),
                payload=code_payload,
            )
            plan = PlanIR(run_id=run_id, nodes=(code_node,))
            ctx = ExecCtx(run_id=run_id, freeze_mode=freeze_mode, budget=budget_limit)

            if backend_used == "ptc":
                exec_result = await ptc.execute(plan, ctx)
            elif backend_used in ("monty", "selector"):
                exec_result = await selector.execute(plan, ctx)
                backend_used = "selector" if backend_used == "selector" else backend_used
            else:
                invalid = Err(
                    kind=Kind.VALIDATION,
                    retryable=False,
                    blame=Blame.SYS,
                    msg=f"invalid executor_backend={settings.executor_backend!r}",
                )
                exec_result = ExecResult(run_id=run_id, node_outputs={}, usage=Usage(), err=invalid)
            result_json = json.dumps(pack_contract(exec_result))
            err_json = json.dumps(pack_contract(exec_result.err)) if exec_result.err else None

        exec_result = parse_contract(ExecResult, json.loads(result_json))
        err = parse_contract(Err, json.loads(err_json)) if err_json else exec_result.err
        code_meta = pack_stored(CODE_PLAN_ID, CODE_PLAN_V, code_plan)

        in_env = _pack_step_input(
            StepKind.CODE_EXEC,
            {"language": code_plan.language, "backend": backend_used},
        )
        out_env = _pack_step_output(
            {
                "node_outputs": exec_result.node_outputs,
                "usage": pack_contract(exec_result.usage),
                "backend": backend_used,
            },
            err,
        )
        await _insert_step_row(
            s,
            run_id=run_id,
            step_idx=step_idx,
            kind=StepKind.CODE_EXEC,
            input_env=in_env,
            output_env=out_env,
        )

        artifact_id = str(uuid.uuid4())
        s.add(
            ArtifactRow(
                artifact_id=artifact_id,
                run_id=run_id,
                blob_uri=f"inline:{artifact_id}",
                meta=pack_contract(code_meta),
            )
        )
        for kind, used, limit in watermark_hits(
            budget_limit,
            exec_result.usage,
            ratio=settings.budget_watermark_ratio,
        ):
            await _append_event_row(
                s,
                run_id,
                "budget.watermark",
                {
                    "where": "node.code",
                    "kind": kind,
                    "used": used,
                    "limit": limit,
                },
            )
        if bridge is not None:
            for kind, used, limit in bridge.drain_watermarks():
                await _append_event_row(
                    s,
                    run_id,
                    "budget.watermark",
                    {
                        "where": "executor.tool_bridge",
                        "kind": kind,
                        "used": used,
                        "limit": limit,
                    },
                )
        await _append_event_row(s, run_id, "step.done", {"step_idx": step_idx, "kind": "code_exec"})
    return result_json
