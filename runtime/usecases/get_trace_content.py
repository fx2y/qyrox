"""get_trace_content usecase: inline trace view for browser-readable JSON endpoint.

Unlike export_run_trace (which writes JSONL to disk), this returns a TraceView
directly so the API can serve it without requiring local filesystem access.
"""

from __future__ import annotations

from contracts.api import TraceView
from contracts.codec import pack_contract
from contracts.errors import Err
from contracts.run import RunStatus
from runtime.ports.store import ArtifactStore, EventStore, RunStore, StepStore


async def get_trace_content(
    run_id: str,
    *,
    run_store: RunStore,
    event_store: EventStore,
    step_store: StepStore,
    artifact_store: ArtifactStore | None = None,
) -> TraceView | None | Err:
    """Return inline TraceView for run_id; None if run does not exist."""
    run = await run_store.get_run(run_id)
    if run is None:
        return None
    if isinstance(run, Err):
        return run

    events = await event_store.fetch_events_after(run_id, -1)
    if isinstance(events, Err):
        return events

    event_dicts: list[dict[str, object]] = [pack_contract(ev) for ev in events]

    return TraceView(
        run_id=run_id,
        status=RunStatus(run.status),
        events=tuple(event_dicts),
    )
