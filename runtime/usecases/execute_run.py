"""execute_run usecase: C2B interim pipeline. Will be replaced by DBOS workflow in C2C.

Pipeline: step0 normalize → step1 model_call → step2* tool_calls → step3 finalize.
Each step is an immutable append to the ledger via StepStore.
Events are appended directly to EventStore (not projected).
run.status transitions: PENDING → RUNNING → DONE | ERR.
"""

from __future__ import annotations

import json
import time
import uuid

from contracts.agent import RunInput, RunOutput
from contracts.base import StoredEnvelope
from contracts.codec import pack_contract, pack_stored
from contracts.errors import Err
from contracts.events import EVENT_SCHEMA_ID, EVENT_SCHEMA_V, EventEnvelope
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
from runtime.ports.model import ModelGateway, ToolCallInfo
from runtime.ports.store import ArtifactStore, EventStore, RunStore, StepStore
from runtime.steps.finalize import finalize_output
from runtime.steps.normalize import normalize_input


def _ts() -> float:
    return time.time()


def _make_step_input(kind: StepKind, data: dict) -> StoredEnvelope:
    return pack_stored(STEP_SPEC_ID, STEP_SPEC_V, StepSpec(kind=kind, data=data))


def _make_step_output(data: dict, err: Err | None = None) -> StoredEnvelope:
    return pack_stored(STEP_SPEC_ID, STEP_SPEC_V, StepOutput(data=data, err=err))


def _make_event(run_id: str, seq: int, ev_type: str, payload: dict) -> EventEnvelope:
    return EventEnvelope(seq=seq, type=ev_type, ts=_ts(), run_id=run_id, payload=payload)


async def _append_step_or_err(
    step_store: StepStore,
    run_id: str,
    kind: StepKind,
    input_env: StoredEnvelope,
    output_env: StoredEnvelope | None,
) -> int | Err:
    """Get next idx, append step, return step_idx or Err."""
    idx = await step_store.next_step_idx(run_id)
    if isinstance(idx, Err):
        return idx
    err = await step_store.append_step(run_id, idx, kind, input_env, output_env)
    if isinstance(err, Err):
        return err
    return idx


async def _emit(
    event_store: EventStore, run_id: str, seq: int, ev_type: str, payload: dict
) -> None | Err:
    return await event_store.append_event(run_id, _make_event(run_id, seq, ev_type, payload))


async def _store_model_audit(
    artifact_store: ArtifactStore,
    *,
    run_id: str,
    step_idx: int,
    model_id: str,
    prompt: str,
    result: RunOutput | Err,
    raw_json: str | None,
) -> str | Err:
    record = ModelCallRecord(
        run_id=run_id,
        step_idx=step_idx,
        model_id=model_id,
        prompt=prompt,
        raw_json=raw_json,
        parsed=pack_contract(result) if isinstance(result, RunOutput) else None,
        err=result if isinstance(result, Err) else None,
    )
    meta = pack_stored(MODEL_CALL_ID, MODEL_CALL_V, record)
    data = json.dumps(pack_contract(meta)).encode()
    # blob_uri is "inline:<sha256-ish>" for local storage; C2D+ moves to real blob
    blob_uri = f"inline:{uuid.uuid4().hex}"
    return await artifact_store.append_artifact(run_id, blob_uri, meta)


async def _store_tool_audit(
    artifact_store: ArtifactStore,
    *,
    run_id: str,
    step_idx: int,
    tc: ToolCallInfo,
) -> str | Err:
    record = ToolCallRecord(
        run_id=run_id,
        step_idx=step_idx,
        tool_id=tc.tool_id,
        in_payload=tc.in_payload,
        out_payload=tc.out_payload,
        err=tc.err,
    )
    meta = pack_stored(TOOL_CALL_ID, TOOL_CALL_V, record)
    blob_uri = f"inline:{uuid.uuid4().hex}"
    return await artifact_store.append_artifact(run_id, blob_uri, meta)


async def execute_run(
    run_id: str,
    inp: RunInput,
    *,
    model_gw: ModelGateway,
    run_store: RunStore,
    step_store: StepStore,
    event_store: EventStore,
    artifact_store: ArtifactStore,
) -> RunOutput | Err:
    """C2B interim run pipeline. Appends events directly; no projector.

    Steps: normalize (0) → model_call (1) → tool_call* (2+) → finalize (N).
    Status: PENDING → RUNNING → DONE | ERR.
    """
    seq = 0  # monotonic event sequence counter

    # Mark RUNNING + emit run.started
    status_err = await run_store.set_run_status(run_id, RunStatus.RUNNING)
    if isinstance(status_err, Err):
        return status_err
    ev_err = await _emit(event_store, run_id, seq, "run.started", {"status": "RUNNING"})
    if isinstance(ev_err, Err):
        return ev_err
    seq += 1

    # step0: normalize_input (pure)
    normalized = normalize_input(inp)
    s0_in = _make_step_input(StepKind.NORMALIZE, {"user_text": inp.user_text})
    s0_out = _make_step_output({"user_text": normalized.user_text})
    s0_idx = await _append_step_or_err(step_store, run_id, StepKind.NORMALIZE, s0_in, s0_out)
    if isinstance(s0_idx, Err):
        return s0_idx

    # step1: model_call
    run_result = await model_gw.run_tracked(normalized)
    result = run_result.output

    s1_data = {"answer": result.answer} if isinstance(result, RunOutput) else {}
    s1_err = result if isinstance(result, Err) else None
    s1_in = _make_step_input(StepKind.MODEL_CALL, {"model_id": run_result.model_id})
    s1_out = _make_step_output(s1_data, s1_err)
    s1_idx = await _append_step_or_err(step_store, run_id, StepKind.MODEL_CALL, s1_in, s1_out)
    if isinstance(s1_idx, Err):
        return s1_idx

    audit_err = await _store_model_audit(
        artifact_store,
        run_id=run_id,
        step_idx=s1_idx,
        model_id=run_result.model_id,
        prompt=normalized.user_text,
        result=result,
        raw_json=run_result.raw_json,
    )
    if isinstance(audit_err, Err):
        return audit_err

    # step2*: tool_calls (if any)
    for tc in run_result.tool_calls:
        tc_data = {"tool": tc.tool_id, "in": tc.in_payload, "out": tc.out_payload or {}}
        tc_err_val = tc.err
        tc_in = _make_step_input(StepKind.TOOL_CALL, {"tool_id": tc.tool_id})
        tc_out = _make_step_output(tc_data, tc_err_val)
        tc_idx = await _append_step_or_err(
            step_store, run_id, StepKind.TOOL_CALL, tc_in, tc_out
        )
        if isinstance(tc_idx, Err):
            return tc_idx
        tool_audit = await _store_tool_audit(
            artifact_store, run_id=run_id, step_idx=tc_idx, tc=tc
        )
        if isinstance(tool_audit, Err):
            return tool_audit

    # step3: finalize
    final_output_dict = finalize_output(result)
    sf_in = _make_step_input(StepKind.FINALIZE, {})
    sf_out = _make_step_output(
        final_output_dict if isinstance(result, RunOutput) else {},
        result if isinstance(result, Err) else None,
    )
    sf_idx = await _append_step_or_err(
        step_store, run_id, StepKind.FINALIZE, sf_in, sf_out
    )
    if isinstance(sf_idx, Err):
        return sf_idx

    # Terminal run status + event
    final_status = RunStatus.DONE if isinstance(result, RunOutput) else RunStatus.ERR
    status_err = await run_store.set_run_status(run_id, final_status)
    if isinstance(status_err, Err):
        return status_err
    ev_type = "run.done" if final_status == RunStatus.DONE else "run.err"
    ev_err = await _emit(event_store, run_id, seq, ev_type, {"status": final_status})
    if isinstance(ev_err, Err):
        return ev_err

    return result
