"""Unit tests for SSE stream generator edge behavior."""

from __future__ import annotations

from contracts.api import RunListQuery, RunListView
from contracts.events import EventEnvelope
from contracts.run import RunSpec, RunStatus, RunView
from runtime.usecases.stream_events import gen_events


class _RunStore:
    async def create_run(self, run_id: str, spec: RunSpec):
        return None

    async def set_run_status(self, run_id: str, status: RunStatus):
        return None

    async def get_run(self, run_id: str) -> RunView:
        return RunView(run_id=run_id, status=RunStatus.RUNNING)

    async def list_runs(self, query: RunListQuery) -> RunListView:
        _ = query
        return RunListView(items=())


class _EventStore:
    async def append_event(self, run_id: str, event: EventEnvelope):
        return None

    async def fetch_events_after(self, run_id: str, after_seq: int) -> list[EventEnvelope]:
        return []


async def test_gen_events_stops_when_client_disconnected() -> None:
    async def _gone() -> bool:
        return True

    out = [
        item
        async for item in gen_events(
            "run-1",
            _EventStore(),
            _RunStore(),
            is_disconnected=_gone,
        )
    ]
    assert out == []
