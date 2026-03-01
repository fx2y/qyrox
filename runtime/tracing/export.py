"""JSONL trace exporter: emit one trace file per run to .tmp/traces/{run_id}.jsonl.

Trace covers: ordered events, step envelopes, timing facts, artifact refs.
URI convention: file:.tmp/traces/{run_id}.jsonl
"""

from __future__ import annotations

import json
from pathlib import Path

from contracts.base import StoredEnvelope
from contracts.codec import pack_contract, parse_contract
from contracts.errors import Err
from contracts.execution import Usage
from runtime.ports.store import ArtifactStore, EventStore, StepStore

_TRACE_DIR = Path(".tmp/traces")


def _aggregate_usage(steps: list[dict[str, object]]) -> Usage:
    used = Usage()
    for step in steps:
        output = step.get("output")
        if not isinstance(output, dict):
            continue
        try:
            env = parse_contract(StoredEnvelope, output)
        except Exception:
            continue
        data = env.body.get("data")
        if not isinstance(data, dict):
            continue
        usage_raw = data.get("usage")
        if not isinstance(usage_raw, dict):
            continue
        try:
            u = parse_contract(Usage, usage_raw)
        except Exception:
            continue
        used = Usage(
            tokens_in=used.tokens_in + u.tokens_in,
            tokens_out=used.tokens_out + u.tokens_out,
            tool_calls=used.tool_calls + u.tool_calls,
            tool_bytes=used.tool_bytes + u.tool_bytes,
            steps=used.steps + u.steps,
            depth=max(used.depth, u.depth),
            subcalls=used.subcalls + u.subcalls,
        )
    return used


def _estimate_usd(used: Usage) -> float:
    # Simple deterministic estimator until provider-native billing is persisted.
    token_cost = (used.tokens_in + used.tokens_out) * 0.000001
    tool_cost = used.tool_calls * 0.0001
    bytes_cost = used.tool_bytes * 0.00000001
    return round(token_cost + tool_cost + bytes_cost, 6)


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

    steps = await step_store.list_step_rows(run_id)
    if isinstance(steps, Err):
        return steps

    artifacts: list[dict[str, object]] = []
    if artifact_store is not None:
        artifacts_or_err = await artifact_store.list_artifacts(run_id)
        if isinstance(artifacts_or_err, Err):
            return artifacts_or_err
        artifacts = artifacts_or_err

    _TRACE_DIR.mkdir(parents=True, exist_ok=True)
    out_path = _TRACE_DIR / f"{run_id}.jsonl"

    event_count = 0
    step_count = 0
    used = _aggregate_usage(steps)
    usd = _estimate_usd(used)
    with out_path.open("w", encoding="utf-8") as f:
        for ev in events:
            event_count += 1
            f.write(json.dumps({"type": "event", "payload": pack_contract(ev)}) + "\n")
        for step in steps:
            step_count += 1
            started = step.get("started_at")
            ended = step.get("ended_at")
            duration_ms = None
            if isinstance(started, str) and isinstance(ended, str):
                try:
                    from datetime import datetime

                    st = datetime.fromisoformat(started)
                    ed = datetime.fromisoformat(ended)
                    duration_ms = int((ed - st).total_seconds() * 1000)
                except ValueError:
                    duration_ms = None
            f.write(
                json.dumps(
                    {
                        "type": "step",
                        "payload": {**step, "duration_ms": duration_ms},
                    }
                )
                + "\n"
            )
        for artifact in artifacts:
            f.write(json.dumps({"type": "artifact", "payload": artifact}) + "\n")
        f.write(
            json.dumps(
                {
                    "type": "trace.meta",
                    "payload": {
                        "run_id": run_id,
                        "event_count": event_count,
                        "step_count": step_count,
                        "artifact_count": len(artifacts),
                        "cost": {
                            "currency": "usd",
                            "estimated": usd,
                            "tokens_in": used.tokens_in,
                            "tokens_out": used.tokens_out,
                            "tool_calls": used.tool_calls,
                            "tool_bytes": used.tool_bytes,
                        },
                    },
                }
            )
            + "\n"
        )

    return f"file:{out_path}"
