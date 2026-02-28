"""DBOS workflow: durable run orchestrator. Import before DBOS.launch().

run_workflow sequences @DBOS.step calls only; no ambient I/O in the workflow body.
Exactly-once: caller must use SetWorkflowID(run_id) before DBOS.start_workflow().

C2C exit gate: POST /runs starts/awaits this workflow; duplicate run_id reuses checkpoint.
"""

from __future__ import annotations

import json

from dbos import DBOS

from contracts.agent import RunOutput
from contracts.errors import Err
from contracts.run import RunStatus
from contracts.step import StepKind  # noqa: F401 - ensure contracts available
from infra.dbos.steps import (
    step_model_call,
    step_record_finalize,
    step_record_normalize,
    step_record_tool_call,
    step_set_run_running,
    step_set_run_terminal,
)


@DBOS.workflow()
async def run_workflow(
    run_id: str,
    user_text: str,
    model_id: str,
    freeze_mode: bool = False,
) -> str:
    """Durable run orchestrator. Returns JSON-serialized RunOutput|Err dict.

    Step index allocation (deterministic counter):
      0: normalize
      1: model_call (records tool_call sub-steps inline)
      2+N: per tool_call (N = len(tool_calls))
      final: finalize
    """
    step_idx = 0

    # Mark RUNNING + emit run.started (one atomic step)
    await step_set_run_running(run_id)

    # step0: normalize (pure; record in ledger)
    await step_record_normalize(run_id, step_idx, user_text)
    step_idx += 1

    # step1: model call (side-effectful; freeze-aware)
    model_result_json: str = await step_model_call(
        run_id, step_idx, user_text, model_id, freeze_mode
    )
    step_idx += 1

    model_result: dict = json.loads(model_result_json)

    # step2*: record individual tool calls
    for tc in model_result.get("tool_calls", []):
        await step_record_tool_call(
            run_id,
            step_idx,
            tc["tool_id"],
            json.dumps(tc["in_payload"]),
            json.dumps(tc["out_payload"]) if tc.get("out_payload") is not None else None,
            json.dumps(tc["err"]) if tc.get("err") else None,
        )
        step_idx += 1

    # Build final RunOutput|Err from model result
    if model_result.get("err"):
        from contracts.codec import parse_contract
        result: RunOutput | Err = parse_contract(Err, model_result["err"])
    else:
        from contracts.base import ContractMeta
        result = RunOutput(
            meta=ContractMeta(id="agent", v=1), answer=model_result["answer"]
        )

    # stepN: finalize (record)
    from contracts.codec import pack_contract
    await step_record_finalize(run_id, step_idx, json.dumps(pack_contract(result)))

    # Terminal status + event
    final_status = RunStatus.DONE if isinstance(result, RunOutput) else RunStatus.ERR
    ev_type = "run.done" if final_status == RunStatus.DONE else "run.err"
    await step_set_run_terminal(run_id, final_status, ev_type)

    return json.dumps(pack_contract(result))
