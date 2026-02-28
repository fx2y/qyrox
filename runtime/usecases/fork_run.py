"""fork_run usecase: fork a durable run from step N into a new run_id."""

from __future__ import annotations

import uuid

from contracts.agent import RunOutput
from contracts.errors import Err
from runtime.ports.durable import DurableRunner


async def fork_run(
    source_run_id: str,
    from_step: int,
    *,
    durable_runner: DurableRunner,
    new_run_id: str | None = None,
) -> tuple[str, RunOutput | Err]:
    """Fork source run from step N. Returns (new_run_id, result)."""
    nid = new_run_id or str(uuid.uuid4())
    result = await durable_runner.fork(source_run_id, from_step, nid)
    return nid, result
