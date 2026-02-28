"""execute_run usecase: full durable step pipeline for C1B.

Pipeline: step0 normalize_input → step1 model_call → step2* tool_calls → step3 finalize_output.
Each step is an immutable append to the ledger; run.status transitions PENDING→RUNNING→DONE|ERR.
persist_model_call stores ModelCallRecord as JSON blob for audit/replay.
"""

from __future__ import annotations

import json
import uuid

from contracts.agent import RunInput, RunOutput
from contracts.base import ContractMeta
from contracts.codec import pack_contract
from contracts.errors import Err
from contracts.model_call import MODEL_CALL_CONTRACT_ID, MODEL_CALL_V, ModelCallRecord
from contracts.run import RunStatus
from contracts.step import BlobMeta, StepState, StepStatus
from contracts.tool_call import ToolCallRecord
from runtime.ports.model import ModelGateway, ToolCallInfo
from runtime.ports.store import BlobStore, RunStore, StepStore, ToolCallStore
from runtime.steps.finalize import finalize_output
from runtime.steps.normalize import normalize_input

_CALL_META = ContractMeta(id=MODEL_CALL_CONTRACT_ID, v=MODEL_CALL_V)
_STEP_META = ContractMeta(id="step", v=1)


async def _next_idx(step_store: StepStore, run_id: str) -> int | Err:
    return await step_store.next_idx(run_id)


async def _append(
    step_store: StepStore,
    run_id: str,
    name: str,
    state: StepState,
    status: StepStatus,
) -> str | Err:
    idx = await _next_idx(step_store, run_id)
    if isinstance(idx, Err):
        return idx
    return await step_store.append_step(run_id, idx, name, state, status)


def _model_step_state(result: RunOutput | Err) -> StepState:
    if isinstance(result, RunOutput):
        return StepState(meta=_STEP_META, data={"answer": result.answer})
    return StepState(meta=_STEP_META, data={}, err=result)


def _tool_step_state(tc: ToolCallInfo) -> StepState:
    if tc.err is None:
        return StepState(
            meta=_STEP_META,
            data={"tool": tc.tool_id, "in": tc.in_payload, "out": tc.out_payload or {}},
        )
    return StepState(meta=_STEP_META, data={"tool": tc.tool_id}, err=tc.err)


async def _set_run_status(run_store: RunStore, run_id: str, status: RunStatus) -> None | Err:
    return await run_store.set_run_status(run_id, status)


async def _append_step(
    step_store: StepStore,
    run_id: str,
    name: str,
    state: StepState,
    status: StepStatus,
) -> str | Err:
    return await _append(step_store, run_id, name, state, status)


async def _persist_tool_call(
    tool_store: ToolCallStore,
    *,
    run_id: str,
    step_id: str,
    tc_info: ToolCallInfo,
) -> str | Err:
    record = ToolCallRecord(
        id=str(uuid.uuid4()),
        run_id=run_id,
        step_id=step_id,
        tool_id=tc_info.tool_id,
        in_meta=tc_info.in_meta,
        in_payload=tc_info.in_payload,
        out_meta=tc_info.out_meta,
        out_payload=tc_info.out_payload,
        err=tc_info.err,
    )
    return await tool_store.append_tool_call(record)


async def persist_model_call(
    blob_store: BlobStore,
    *,
    run_id: str,
    step_id: str | None,
    model_id: str,
    prompt: str,
    result: RunOutput | Err,
    raw_json: str | None = None,
) -> BlobMeta | Err:
    """Serialize a ModelCallRecord and store it as an immutable blob row."""
    record = ModelCallRecord(
        meta=_CALL_META,
        id=str(uuid.uuid4()),
        run_id=run_id,
        step_id=step_id,
        model_id=model_id,
        prompt=prompt,
        raw_json=raw_json,
        parsed=pack_contract(result) if isinstance(result, RunOutput) else None,
        err=result if isinstance(result, Err) else None,
    )
    data = json.dumps(pack_contract(record)).encode()
    return await blob_store.append_blob(run_id, "application/json; schema=model_call", data)


async def execute_run(
    run_id: str,
    inp: RunInput,
    *,
    model_gw: ModelGateway,
    run_store: RunStore,
    step_store: StepStore,
    tool_store: ToolCallStore,
    blob_store: BlobStore,
) -> RunOutput | Err:
    """Run the full durable pipeline for run_id. Returns final typed output or Err.

    Steps appended: normalize_input (0), model_call (1), tool_call* (2+), finalize_output (N).
    run.status transitions: PENDING → RUNNING → DONE | ERR.
    """
    # Mark RUNNING
    err = await _set_run_status(run_store, run_id, RunStatus.RUNNING)
    if isinstance(err, Err):
        return err

    # step0: normalize_input (pure)
    normalized, s0_state = normalize_input(inp)
    s0_res = await _append_step(step_store, run_id, "normalize_input", s0_state, StepStatus.DONE)
    if isinstance(s0_res, Err):
        return s0_res

    # step1: model_call (via gateway; captures tool calls internally)
    run_result = await model_gw.run_tracked(normalized)
    result = run_result.output

    s1_status = StepStatus.DONE if isinstance(result, RunOutput) else StepStatus.ERR
    s1_res = await _append_step(
        step_store, run_id, "model_call", _model_step_state(result), s1_status
    )
    if isinstance(s1_res, Err):
        return s1_res

    model_blob = await persist_model_call(
        blob_store,
        run_id=run_id,
        step_id=s1_res,
        model_id=run_result.model_id,
        prompt=normalized.user_text,
        result=result,
        raw_json=run_result.raw_json,
    )
    if isinstance(model_blob, Err):
        return model_blob

    # step2: tool_calls (if any - appended AFTER model call completes)
    for tc_info in run_result.tool_calls:
        tc_status = StepStatus.DONE if tc_info.err is None else StepStatus.ERR
        tc_step_res = await _append_step(
            step_store, run_id, "tool_call", _tool_step_state(tc_info), tc_status
        )
        if isinstance(tc_step_res, Err):
            return tc_step_res
        tc_record = await _persist_tool_call(
            tool_store,
            run_id=run_id,
            step_id=tc_step_res,
            tc_info=tc_info,
        )
        if isinstance(tc_record, Err):
            return tc_record

    # step3: finalize_output
    final_state = finalize_output(result)
    final_status = StepStatus.DONE if isinstance(result, RunOutput) else StepStatus.ERR
    final_step = await _append_step(
        step_store, run_id, "finalize_output", final_state, final_status
    )
    if isinstance(final_step, Err):
        return final_step

    # Set terminal run status
    final_run_status = RunStatus.DONE if isinstance(result, RunOutput) else RunStatus.ERR
    err = await _set_run_status(run_store, run_id, final_run_status)
    if isinstance(err, Err):
        return err

    return result
