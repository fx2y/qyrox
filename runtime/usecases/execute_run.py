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
from contracts.errors import Blame, Err, Kind
from contracts.model_call import MODEL_CALL_CONTRACT_ID, MODEL_CALL_V, ModelCallRecord
from contracts.run import RunStatus
from contracts.step import BlobMeta, StepState, StepStatus
from contracts.tool_call import ToolCallRecord
from contracts.tool_lookup import (
    LOOKUP_IN_CONTRACT_ID,
    LOOKUP_IN_V,
    LOOKUP_OUT_CONTRACT_ID,
    LOOKUP_OUT_V,
    LOOKUP_TOOL_ID,
)
from runtime.ports.model import ModelGateway, ToolCallInfo
from runtime.ports.store import BlobStore, RunStore, StepStore, ToolCallStore
from runtime.steps.finalize import finalize_output
from runtime.steps.normalize import normalize_input

_CALL_META = ContractMeta(id=MODEL_CALL_CONTRACT_ID, v=MODEL_CALL_V)
_TOOL_IN_META = ContractMeta(id=LOOKUP_IN_CONTRACT_ID, v=LOOKUP_IN_V)
_TOOL_OUT_META = ContractMeta(id=LOOKUP_OUT_CONTRACT_ID, v=LOOKUP_OUT_V)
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
    if tc.err_msg is None:
        return StepState(
            meta=_STEP_META,
            data={"tool": tc.tool_name, "in": tc.in_payload, "out": tc.out_payload or {}},
        )
    err = Err(kind=Kind.TOOL, retryable=False, blame=Blame.SYS, msg=tc.err_msg)
    return StepState(meta=_STEP_META, data={"tool": tc.tool_name}, err=err)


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
    err = await run_store.set_run_status(run_id, RunStatus.RUNNING)
    if isinstance(err, Err):
        return err

    # step0: normalize_input (pure)
    normalized, s0_state = normalize_input(inp)
    s0_res = await _append(step_store, run_id, "normalize_input", s0_state, StepStatus.DONE)
    if isinstance(s0_res, Err):
        await run_store.set_run_status(run_id, RunStatus.ERR)
        return s0_res

    # step1: model_call (via gateway; captures tool calls internally)
    run_result = await model_gw.run_tracked(normalized)
    result = run_result.output

    s1_status = StepStatus.DONE if isinstance(result, RunOutput) else StepStatus.ERR
    s1_res = await _append(step_store, run_id, "model_call", _model_step_state(result), s1_status)
    s1_id = s1_res if isinstance(s1_res, str) else None

    await persist_model_call(
        blob_store,
        run_id=run_id,
        step_id=s1_id,
        model_id=getattr(model_gw, "_model_id", "unknown"),
        prompt=normalized.user_text,
        result=result,
    )

    # step2: tool_calls (if any - appended AFTER model call completes)
    for tc_info in run_result.tool_calls:
        tc_status = StepStatus.DONE if tc_info.err_msg is None else StepStatus.ERR
        tc_step_res = await _append(
            step_store, run_id, "tool_call", _tool_step_state(tc_info), tc_status
        )
        tc_step_id = tc_step_res if isinstance(tc_step_res, str) else str(uuid.uuid4())

        tc_out_meta = _TOOL_OUT_META if tc_info.out_payload else None
        record = ToolCallRecord(
            id=str(uuid.uuid4()),
            run_id=run_id,
            step_id=tc_step_id,
            tool_id=LOOKUP_TOOL_ID,
            in_meta=_TOOL_IN_META,
            in_payload=tc_info.in_payload,
            out_meta=tc_out_meta,
            out_payload=tc_info.out_payload,
            err=Err(kind=Kind.TOOL, retryable=False, blame=Blame.SYS, msg=tc_info.err_msg)
            if tc_info.err_msg
            else None,
        )
        await tool_store.append_tool_call(record)

    # step3: finalize_output
    final_state = finalize_output(result)
    final_status = StepStatus.DONE if isinstance(result, RunOutput) else StepStatus.ERR
    await _append(step_store, run_id, "finalize_output", final_state, final_status)

    # Set terminal run status
    final_run_status = RunStatus.DONE if isinstance(result, RunOutput) else RunStatus.ERR
    await run_store.set_run_status(run_id, final_run_status)

    return result
