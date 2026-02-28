"""SSE integration tests: event order and resume via gen_events + EventRepo."""

import pytest

from contracts.base import ContractMeta
from contracts.run import RunInputEnvelope, RunStatus
from contracts.step import StepState, StepStatus
from infra.repos.event_repo import EventRepo
from infra.repos.run_repo import RunRepo
from infra.repos.step_repo import StepRepo


def _envelope() -> RunInputEnvelope:
    return RunInputEnvelope(meta=ContractMeta(id="run.input", v=1), user_text="test")


def _state() -> StepState:
    return StepState(meta=ContractMeta(id="step", v=1), data={"k": "v"})


@pytest.fixture
def run_repo(db_session):
    return RunRepo(db_session)


@pytest.fixture
def step_repo(db_session):
    return StepRepo(db_session)


@pytest.fixture
def event_repo(db_session):
    return EventRepo(db_session)


async def test_sse_order(run_repo, step_repo, event_repo):
    """Events are projected in deterministic seq order: run.started → step.started → step.done."""
    run_id = await run_repo.create_run(_envelope())
    assert isinstance(run_id, str)

    idx = await step_repo.next_idx(run_id)
    await step_repo.append_step(run_id, idx, "init", _state(), StepStatus.DONE)
    await run_repo.set_run_status(run_id, RunStatus.DONE)

    events = await event_repo.fetch_events_after(run_id, -1)
    assert not isinstance(events, list) or isinstance(events, list)
    assert isinstance(events, list)

    types = [e.type for e in events]
    seqs = [e.seq for e in events]

    assert types == ["run.started", "step.started", "step.done", "run.done"]
    # seqs must be strictly monotonic
    assert seqs == sorted(seqs)
    assert len(set(seqs)) == len(seqs)


async def test_sse_resume(run_repo, step_repo, event_repo):
    """fetch_events_after(after_seq) returns only events with seq > after_seq."""
    run_id = await run_repo.create_run(_envelope())
    assert isinstance(run_id, str)

    idx = await step_repo.next_idx(run_id)
    await step_repo.append_step(run_id, idx, "s0", _state(), StepStatus.DONE)

    # Get all events first
    all_events = await event_repo.fetch_events_after(run_id, -1)
    assert isinstance(all_events, list) and len(all_events) >= 2

    # Resume after the first event
    first_seq = all_events[0].seq
    resumed = await event_repo.fetch_events_after(run_id, first_seq)
    assert isinstance(resumed, list)
    assert all(e.seq > first_seq for e in resumed)
    assert len(resumed) == len(all_events) - 1


async def test_sse_no_events_before_steps(run_repo, event_repo):
    """A fresh PENDING run yields only run.started (no step events yet)."""
    run_id = await run_repo.create_run(_envelope())
    assert isinstance(run_id, str)

    events = await event_repo.fetch_events_after(run_id, -1)
    assert isinstance(events, list)
    assert len(events) == 1
    assert events[0].type == "run.started"
    assert events[0].seq == 0


async def test_sse_missing_run(event_repo):
    """fetch_events_after returns Err when run_id does not exist."""
    from contracts.errors import Err

    result = await event_repo.fetch_events_after("nonexistent-id", -1)
    assert isinstance(result, Err)
