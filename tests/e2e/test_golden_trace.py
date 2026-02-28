"""Golden trace test: deterministic event projection must match canonical fixture.

Uses pure project_run_events (no DB) for stability. Strips ts + step_id/run_id
before compare so fixture is diff-readable on behavior changes.

Update fixture: uv run python -c "
from tests.e2e.test_golden_trace import write_golden; write_golden()
"
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from contracts.events import EventEnvelope

GOLDEN = Path(__file__).parent.parent / "fixtures" / "run_golden.jsonl"


@dataclass
class _Run:
    id: str = "golden-run-id"
    status: str = "DONE"
    created_at: float = 1_000_000.0


@dataclass
class _Step:
    id: str
    idx: int
    name: str
    status: str
    started_at: float | None = None
    ended_at: float | None = None


_STEPS = [
    _Step(id="step-0", idx=0, name="normalize_input", status="DONE"),
    _Step(id="step-1", idx=1, name="model_call", status="DONE"),
    _Step(id="step-2", idx=2, name="finalize_output", status="DONE"),
]


def _normalize(e: EventEnvelope) -> dict[str, Any]:
    """Strip unstable fields (ts, step_id, run_id) before comparison."""
    d: dict[str, Any] = json.loads(e.model_dump_json())
    d.pop("ts", None)
    payload: dict[str, Any] = d.get("payload") or {}
    if "step_id" in payload:
        payload["step_id"] = "STEP_ID"
    d["run_id"] = "RUN_ID"
    return d


def _load_golden() -> list[dict[str, Any]]:
    return [json.loads(line) for line in GOLDEN.read_text().splitlines() if line.strip()]


def _project() -> list[dict[str, Any]]:
    from runtime.events.projector import RunFacts, StepFacts, project_run_events

    # _Run and _Step satisfy RunFacts/StepFacts structural protocols
    run: RunFacts = _Run()  # type: ignore[assignment]
    steps: list[StepFacts] = _STEPS  # type: ignore[list-item]
    events = project_run_events(run, steps)
    return [_normalize(e) for e in events]


def write_golden() -> None:
    """Regenerate the golden fixture. Call when projection semantics change intentionally."""
    rows = _project()
    GOLDEN.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    print(f"Wrote {len(rows)} events to {GOLDEN}")


def test_golden_trace_matches_fixture() -> None:
    """Normalized event projection equals stored golden fixture."""
    got = _project()
    expected = _load_golden()
    assert got == expected, (
        "Golden trace mismatch. If intentional, run: "
        "uv run python -c 'from tests.e2e.test_golden_trace import write_golden; write_golden()'"
    )


def test_golden_trace_event_order() -> None:
    """Events are in strictly ascending seq order with correct types."""
    events = _project()
    seqs = [e["seq"] for e in events]
    assert seqs == sorted(seqs), "seqs not sorted"
    assert len(set(seqs)) == len(seqs), "duplicate seqs"
    types = [e["type"] for e in events]
    assert types[0] == "run.started"
    assert types[-1] == "run.done"
    assert "step.started" in types
    assert "step.done" in types
