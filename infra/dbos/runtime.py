"""InfraDurableRunner: DBOS-backed DurableRunner implementation.

submit: SetWorkflowID(run_id) + DBOS.start_workflow + await handle.get_result()
replay: DBOS.fork_workflow from step N (live I/O; no freeze cache)
fork: DBOS.fork_workflow into new_run_id from step N

All DBOS types stay inside this module; runtime sees only the DurableRunner protocol.
"""

from __future__ import annotations

import asyncio
import json

from dbos import DBOS
from dbos._context import SetWorkflowID

from contracts.agent import RunOutput
from contracts.base import ContractMeta
from contracts.codec import parse_contract
from contracts.errors import Blame, Err, Kind
from infra.dbos.workflows import run_workflow


class InfraDurableRunner:
    """DurableRunner backed by DBOS workflows. Constructed once per app lifecycle."""

    def __init__(self, model_id: str) -> None:
        self._model_id = model_id

    async def submit(self, run_id: str, inp) -> RunOutput | Err:
        """Start (or reuse) durable workflow keyed by run_id; block until result."""

        try:
            with SetWorkflowID(run_id):
                handle = DBOS.start_workflow(
                    run_workflow, run_id, inp.user_text, self._model_id, False
                )
            result_json: str = await handle.get_result()
            return _decode_result(result_json)
        except Exception as exc:
            return Err(
                kind=Kind.MODEL,
                retryable=True,
                blame=Blame.SYS,
                msg=f"DBOS workflow error: {exc}",
            )

    async def replay(self, run_id: str, from_step: int) -> RunOutput | Err:
        """Fork run from step N with live I/O (DBOS fork_workflow primitive)."""
        try:
            handle = await asyncio.to_thread(
                DBOS.fork_workflow, run_id, from_step
            )
            result_json: str = await handle.get_result()
            return _decode_result(result_json)
        except Exception as exc:
            return Err(
                kind=Kind.MODEL,
                retryable=False,
                blame=Blame.SYS,
                msg=f"replay error: {exc}",
            )

    async def fork(
        self, source_run_id: str, from_step: int, new_run_id: str
    ) -> RunOutput | Err:
        """Fork source_run_id from step N into new_run_id."""
        try:
            with SetWorkflowID(new_run_id):
                handle = await asyncio.to_thread(
                    DBOS.fork_workflow, source_run_id, from_step
                )
            result_json: str = await handle.get_result()
            return _decode_result(result_json)
        except Exception as exc:
            return Err(
                kind=Kind.MODEL,
                retryable=False,
                blame=Blame.SYS,
                msg=f"fork error: {exc}",
            )


def _decode_result(result_json: str) -> RunOutput | Err:
    """Deserialize workflow return value (JSON-serialized RunOutput|Err) to typed contract."""
    d: dict = json.loads(result_json)
    if "kind" in d and "msg" in d:
        return parse_contract(Err, d)
    return RunOutput(meta=ContractMeta(id="agent", v=1), answer=d.get("answer", ""))
