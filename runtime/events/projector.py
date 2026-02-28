"""Event projector: maps durable run/step facts into ordered EventEnvelopes.

Projection is pure (no DB imports). Seq numbers are deterministic and stable:
  0           : run.started
  2*idx + 1   : step[idx].started
  2*idx + 2   : step[idx].done | step[idx].err  (only if step is terminal)
  2*N + 1     : run.done | run.err  (only if run is terminal; N = max step idx + 1)

RunFacts / StepFacts are structural Protocols so ORM rows satisfy them directly.
"""

from __future__ import annotations

from typing import Protocol

from contracts.base import ContractMeta
from contracts.codec import pack_contract
from contracts.events import EVENT_CONTRACT_ID, EventEnvelope

_RUN_META = ContractMeta(id="run", v=1)
_STEP_META = ContractMeta(id="step", v=1)

_TERMINAL_STEP = {"DONE", "ERR"}
_TERMINAL_RUN = {"DONE", "ERR"}


class RunFacts(Protocol):
    id: str
    status: str
    created_at: float


class StepFacts(Protocol):
    id: str
    idx: int
    name: str
    status: str
    started_at: float | None
    ended_at: float | None


def _run_terminal_ts(run: RunFacts, steps: list[StepFacts]) -> float:
    terminal_step_ts = [s.ended_at for s in steps if s.ended_at is not None]
    if terminal_step_ts:
        return max(terminal_step_ts)
    started_step_ts = [s.started_at for s in steps if s.started_at is not None]
    if started_step_ts:
        return max(started_step_ts)
    return run.created_at


def project_run_events(run: RunFacts, steps: list[StepFacts]) -> list[EventEnvelope]:
    """Return all projected events for run + steps in deterministic seq order."""
    out: list[EventEnvelope] = []

    out.append(
        EventEnvelope(
            seq=0,
            type="run.started",
            ts=run.created_at,
            run_id=run.id,
            payload_meta=ContractMeta(id=EVENT_CONTRACT_ID, v=1),
            payload={"status": run.status, "run_meta": pack_contract(_RUN_META)},
        )
    )

    sorted_steps = sorted(steps, key=lambda s: s.idx)
    for step in sorted_steps:
        out.append(
            EventEnvelope(
                seq=2 * step.idx + 1,
                type="step.started",
                ts=step.started_at or run.created_at,
                run_id=run.id,
                payload_meta=ContractMeta(id=EVENT_CONTRACT_ID, v=1),
                payload={
                    "step_id": step.id,
                    "idx": step.idx,
                    "name": step.name,
                    "step_meta": pack_contract(_STEP_META),
                },
            )
        )
        if step.status in _TERMINAL_STEP:
            out.append(
                EventEnvelope(
                    seq=2 * step.idx + 2,
                    type="step.done" if step.status == "DONE" else "step.err",
                    ts=step.ended_at or run.created_at,
                    run_id=run.id,
                    payload_meta=ContractMeta(id=EVENT_CONTRACT_ID, v=1),
                    payload={
                        "step_id": step.id,
                        "idx": step.idx,
                        "status": step.status,
                        "step_meta": pack_contract(_STEP_META),
                    },
                )
            )

    if run.status in _TERMINAL_RUN:
        terminal_seq = 2 * len(sorted_steps) + 1
        out.append(
            EventEnvelope(
                seq=terminal_seq,
                type="run.done" if run.status == "DONE" else "run.err",
                ts=_run_terminal_ts(run, sorted_steps),
                run_id=run.id,
                payload_meta=ContractMeta(id=EVENT_CONTRACT_ID, v=1),
                payload={"status": run.status, "run_meta": pack_contract(_RUN_META)},
            )
        )

    return out
