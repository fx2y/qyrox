"""Durable runner port: runtime-facing protocol for exactly-once workflow execution.

Runtime usecases depend on DurableRunner; infra/dbos/runtime.py implements it.
"""

from __future__ import annotations

from typing import Protocol

from contracts.agent import RunInput, RunOutput
from contracts.api import ReplayMode
from contracts.errors import Err


class DurableRunner(Protocol):
    """Submit, replay, and fork durable runs. No DBOS types leak above this seam."""

    async def submit(self, run_id: str, inp: RunInput) -> RunOutput | Err:
        """Start (or reuse) a durable workflow keyed by run_id; await its result."""
        ...

    async def replay(
        self,
        run_id: str,
        from_step: int,
        mode: ReplayMode = ReplayMode.LIVE,
    ) -> RunOutput | Err:
        """Replay run from step N using live I/O (DBOS fork_workflow)."""
        ...

    async def fork(self, source_run_id: str, from_step: int, new_run_id: str) -> RunOutput | Err:
        """Fork source run from step N into new_run_id with live I/O."""
        ...
