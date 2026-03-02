"""InfraDurableRunner: DBOS-backed DurableRunner implementation.

submit: SetWorkflowID(run_id) + await DBOS.start_workflow_async() + await handle.get_result()
replay: await DBOS.fork_workflow_async() from step N (live I/O; no freeze cache)
fork: await DBOS.fork_workflow_async() into new_run_id from step N

All DBOS types stay inside this module; runtime sees only the DurableRunner protocol.
"""

from __future__ import annotations

import asyncio
import json

from dbos import DBOS
from dbos._context import SetWorkflowID
from sqlalchemy import select

from contracts.agent import RunOutput
from contracts.api import ReplayMode
from contracts.base import StoredEnvelope
from contracts.codec import parse_contract, safe_parse_contract
from contracts.errors import Blame, Err, Kind
from contracts.run import RunSpec
from contracts.step import StepKind
from infra.db.models import IoFreezeRow, RunRow, StepRow
from infra.dbos import _ctx
from infra.dbos.workflows import run_workflow
from runtime.execution.freeze import call_key


class InfraDurableRunner:
    """DurableRunner backed by DBOS workflows. Constructed once per app lifecycle."""

    # Bounded timeout for blocking on workflow result. Prevents indefinite stalls
    # when DBOS event loop is not draining (R21/R27).
    _RESULT_TIMEOUT: float = 300.0  # 5 min; fail-fast vs open-ended block

    def __init__(self, model_id: str) -> None:
        self._model_id = model_id

    async def submit(self, run_id: str, inp) -> RunOutput | Err:
        """Start (or reuse) durable workflow keyed by run_id; block until result."""

        try:
            with SetWorkflowID(run_id):
                handle = await DBOS.start_workflow_async(
                    run_workflow, run_id, inp.user_text, self._model_id, False
                )
            result_json: str = await asyncio.wait_for(
                handle.get_result(), timeout=self._RESULT_TIMEOUT
            )
            return _decode_result(result_json)
        except TimeoutError:
            return Err(
                kind=Kind.DB,
                retryable=True,
                blame=Blame.SYS,
                msg=f"DBOS workflow timed out after {self._RESULT_TIMEOUT}s (run still PENDING in DBOS)",
            )
        except Exception as exc:
            return Err(
                kind=Kind.DB,
                retryable=True,
                blame=Blame.SYS,
                msg=f"DBOS workflow error: {exc}",
            )

    async def replay(
        self,
        run_id: str,
        from_step: int,
        mode: ReplayMode = ReplayMode.LIVE,
    ) -> RunOutput | Err:
        """Fork run from step N. freeze mode requires io_freeze cache coverage."""
        try:
            if mode == ReplayMode.FREEZE:
                freeze_err = await _ensure_freeze_cache(run_id, from_step, self._model_id)
                if isinstance(freeze_err, Err):
                    return freeze_err
            handle = await DBOS.fork_workflow_async(run_id, from_step)
            result_json: str = await asyncio.wait_for(
                handle.get_result(), timeout=self._RESULT_TIMEOUT
            )
            return _decode_result(result_json)
        except TimeoutError:
            return Err(
                kind=Kind.DB,
                retryable=False,
                blame=Blame.SYS,
                msg=f"replay timed out after {self._RESULT_TIMEOUT}s; DBOS workflow left in PENDING",
            )
        except Exception as exc:
            return Err(
                kind=Kind.DB,
                retryable=False,
                blame=Blame.SYS,
                msg=f"replay error: {exc}",
            )

    async def fork(self, source_run_id: str, from_step: int, new_run_id: str) -> RunOutput | Err:
        """Fork source_run_id from step N into new_run_id."""
        try:
            with SetWorkflowID(new_run_id):
                handle = await DBOS.fork_workflow_async(source_run_id, from_step)
            result_json: str = await asyncio.wait_for(
                handle.get_result(), timeout=self._RESULT_TIMEOUT
            )
            return _decode_result(result_json)
        except TimeoutError:
            return Err(
                kind=Kind.DB,
                retryable=False,
                blame=Blame.SYS,
                msg=f"fork timed out after {self._RESULT_TIMEOUT}s; DBOS workflow left in PENDING",
            )
        except Exception as exc:
            return Err(
                kind=Kind.DB,
                retryable=False,
                blame=Blame.SYS,
                msg=f"fork error: {exc}",
            )


def _decode_result(result_json: str) -> RunOutput | Err:
    """Deserialize workflow return payload to typed RunOutput|Err using codec seam only."""
    try:
        raw = json.loads(result_json)
    except json.JSONDecodeError as exc:
        return Err(
            kind=Kind.DB,
            retryable=True,
            blame=Blame.SYS,
            msg=f"invalid DBOS workflow JSON: {exc}",
        )
    if not isinstance(raw, dict):
        return Err(
            kind=Kind.DB,
            retryable=True,
            blame=Blame.SYS,
            msg="invalid DBOS workflow result: expected object payload",
        )

    out, out_exc = safe_parse_contract(RunOutput, raw)
    if out is not None:
        return out

    err, err_exc = safe_parse_contract(Err, raw)
    if err is not None:
        return err

    return Err(
        kind=Kind.DB,
        retryable=True,
        blame=Blame.SYS,
        msg="invalid DBOS workflow result contract",
        data={
            "run_output_error": str(out_exc),
            "err_error": str(err_exc),
        },
    )


async def _ensure_freeze_cache(run_id: str, from_step: int, model_id: str) -> None | Err:
    """Preflight freeze replay: every replayed MODEL_CALL step must have io_freeze output."""
    try:
        async with _ctx.session_ctx() as session:
            run_row = (
                await session.execute(select(RunRow).where(RunRow.run_id == run_id))
            ).scalar_one_or_none()
            if run_row is None:
                return Err(
                    kind=Kind.DB,
                    retryable=False,
                    blame=Blame.SYS,
                    msg=f"run not found: {run_id}",
                )

            run_input = parse_contract(StoredEnvelope, run_row.input)
            spec = parse_contract(RunSpec, run_input.body)
            key = call_key("model_call", {"user_text": spec.user_text, "model_id": model_id})

            model_step_idxs = (
                (
                    await session.execute(
                        select(StepRow.step_idx)
                        .where(
                            StepRow.run_id == run_id,
                            StepRow.kind == StepKind.MODEL_CALL,
                            StepRow.step_idx >= from_step,
                        )
                        .order_by(StepRow.step_idx)
                    )
                )
                .scalars()
                .all()
            )

            for step_idx in model_step_idxs:
                freeze_row = (
                    await session.execute(
                        select(IoFreezeRow.run_id).where(
                            IoFreezeRow.run_id == run_id,
                            IoFreezeRow.step_idx == step_idx,
                            IoFreezeRow.call_key == key,
                        )
                    )
                ).scalar_one_or_none()
                if freeze_row is None:
                    return Err(
                        kind=Kind.DB,
                        retryable=False,
                        blame=Blame.SYS,
                        msg=(
                            "freeze replay missing io_freeze output "
                            f"for run_id={run_id} step_idx={step_idx}"
                        ),
                    )
    except Exception as exc:
        return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg=str(exc))
    return None
