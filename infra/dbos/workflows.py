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
    step_code_exec,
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
      2: optional code_exec (when model emits code_plan)
      2+N or 3+N: per tool_call (depends on code_exec presence)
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

    # step2: optional code execution path (if model emitted a code_plan payload)
    code_plan = model_result.get("code_plan")
    if code_plan and not model_result.get("err"):
        code_result_json = await step_code_exec(
            run_id,
            step_idx,
            json.dumps(code_plan),
            None,
            None,
            freeze_mode,
        )
        code_result = json.loads(code_result_json)
        if code_result.get("err") is not None:
            model_result["err"] = code_result["err"]
            model_result["answer"] = None
        step_idx += 1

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

        answer = model_result.get("answer")
        result = RunOutput(
            meta=ContractMeta(id="agent", v=1),
            answer=answer if isinstance(answer, str) else "",
        )

    # stepN: finalize (record)
    from contracts.codec import pack_contract

    await step_record_finalize(run_id, step_idx, json.dumps(pack_contract(result)))

    # Terminal status + event
    final_status = RunStatus.DONE if isinstance(result, RunOutput) else RunStatus.ERR
    ev_type = "run.done" if final_status == RunStatus.DONE else "run.err"
    await step_set_run_terminal(run_id, final_status, ev_type)

    return json.dumps(pack_contract(result))
