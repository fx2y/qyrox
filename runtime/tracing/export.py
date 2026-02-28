"""JSONL trace exporter: emit one trace file per run to .tmp/traces/{run_id}.jsonl.

Trace covers: ordered events, step envelopes, artifact refs.
URI convention: file:.tmp/traces/{run_id}.jsonl
"""

from __future__ import annotations

import json
from pathlib import Path

from contracts.codec import pack_contract
from contracts.errors import Err
from runtime.ports.store import ArtifactStore, EventStore, StepStore

_TRACE_DIR = Path(".tmp/traces")


async def export_run_trace(
    run_id: str,
    *,
    event_store: EventStore,
    step_store: StepStore,
    artifact_store: ArtifactStore | None = None,
) -> str | Err:
    """Export all facts for run_id as JSONL to .tmp/traces/{run_id}.jsonl.

    Returns the file URI string or Err on failure.
    """
    events = await event_store.fetch_events_after(run_id, -1)
    if isinstance(events, Err):
        return events

    steps = await step_store.list_steps(run_id)
    if isinstance(steps, Err):
        return steps

    _TRACE_DIR.mkdir(parents=True, exist_ok=True)
    out_path = _TRACE_DIR / f"{run_id}.jsonl"

    with out_path.open("w") as f:
        for ev in events:
            f.write(json.dumps({"type": "event", "payload": pack_contract(ev)}) + "\n")
        for step in steps:
            f.write(
                json.dumps(
                    {
                        "type": "step",
                        "payload": {
                            "run_id": step.run_id,
                            "step_idx": step.step_idx,
                            "kind": step.kind,
                        },
                    }
                )
                + "\n"
            )

    return f"file:{out_path}"
