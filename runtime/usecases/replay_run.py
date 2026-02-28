"""replay_run usecase: trigger a durable replay/fork via DurableRunner."""

from __future__ import annotations

from contracts.agent import RunOutput
from contracts.api import ReplayMode
from contracts.errors import Err
from runtime.ports.durable import DurableRunner


async def replay_run(
    run_id: str,
    from_step: int,
    mode: ReplayMode,
    *,
    durable_runner: DurableRunner,
) -> RunOutput | Err:
    """Replay run from step N in live/freeze mode via durable runner."""
    return await durable_runner.replay(run_id, from_step, mode)
