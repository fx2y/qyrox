"""Unit tests for JSONL trace export."""

from __future__ import annotations

import json
from pathlib import Path

from contracts.api import StepDetailView
from contracts.base import StoredEnvelope
from contracts.events import EventEnvelope
from contracts.step import StepKind
from runtime.tracing.export import export_run_trace


class _EventStore:
    async def append_event(self, run_id: str, event: EventEnvelope):
        return None

    async def fetch_events_after(self, run_id: str, after_seq: int):
        return [
            EventEnvelope(
                seq=0,
                type="run.started",
                ts=1.0,
                run_id=run_id,
                payload={"status": "RUNNING"},
            )
        ]


class _StepStore:
    async def append_step(
        self,
        run_id: str,
        step_idx: int,
        kind: StepKind,
        input_env: StoredEnvelope,
        output_env: StoredEnvelope | None,
    ):
        return None

    async def next_step_idx(self, run_id: str):
        return 0

    async def list_steps(self, run_id: str):
        return []

    async def list_step_rows(self, run_id: str):
        return [
            {
                "run_id": run_id,
                "step_idx": 0,
                "kind": "normalize",
                "started_at": "2026-02-28T00:00:00+00:00",
                "ended_at": "2026-02-28T00:00:01+00:00",
                "input": {},
                "output": {},
            }
        ]

    async def get_step_row(self, run_id: str, step_idx: int) -> StepDetailView | None:
        _ = (run_id, step_idx)
        return None


class _ArtifactStore:
    async def append_artifact(self, run_id: str, blob_uri: str, meta: StoredEnvelope):
        return "a1"

    async def get_artifact(self, run_id: str, blob_uri: str):
        return None

    async def list_artifacts(self, run_id: str):
        return [{"artifact_id": "a1", "run_id": run_id, "blob_uri": "inline:a1", "meta": {}}]


async def test_export_run_trace_writes_events_steps_artifacts(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    uri = await export_run_trace(
        "run-1",
        event_store=_EventStore(),
        step_store=_StepStore(),
        artifact_store=_ArtifactStore(),
    )

    assert isinstance(uri, str)
    assert uri.endswith("run-1.jsonl")
    out_path = tmp_path / ".tmp" / "traces" / "run-1.jsonl"
    lines = out_path.read_text(encoding="utf-8").splitlines()
    assert [json.loads(line)["type"] for line in lines] == [
        "event",
        "step",
        "artifact",
        "trace.meta",
    ]
