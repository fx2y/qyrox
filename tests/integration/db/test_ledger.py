"""Integration: C2 ledger invariants - run/step append-only, monotonic idx, status mutation."""

import uuid

import pytest

from contracts.base import StoredEnvelope
from contracts.codec import pack_stored
from contracts.errors import Err, Kind
from contracts.run import RunSpec, RunStatus
from contracts.step import STEP_SPEC_ID, STEP_SPEC_V, StepKind, StepSpec
from infra.db.models import StepRow
from infra.repos.run_repo import RunRepo
from infra.repos.step_repo import StepRepo


@pytest.fixture
def run_repo(db_session):
    return RunRepo(db_session)


@pytest.fixture
def step_repo(db_session):
    return StepRepo(db_session)


def _spec() -> RunSpec:
    return RunSpec(user_text="hello")


def _step_input(kind: StepKind) -> StoredEnvelope:
    return pack_stored(STEP_SPEC_ID, STEP_SPEC_V, StepSpec(kind=kind, data={}))


def _rid() -> str:
    return str(uuid.uuid4())


async def test_run_step_insert(run_repo, step_repo):
    """create_run then append_step; both persisted and queryable in same session."""
    run_id = _rid()
    err = await run_repo.create_run(run_id, _spec())
    assert err is None

    err = await step_repo.append_step(
        run_id, 0, StepKind.NORMALIZE, _step_input(StepKind.NORMALIZE)
    )
    assert err is None

    run = await run_repo.get_run(run_id)
    assert run is not None and run.status == RunStatus.PENDING

    steps = await step_repo.list_steps(run_id)
    assert isinstance(steps, list) and len(steps) == 1
    assert steps[0].step_idx == 0 and steps[0].kind == StepKind.NORMALIZE


async def test_idx_monotonic(run_repo, step_repo):
    """next_step_idx returns 0, 1, 2 as steps are appended; list_steps preserves order."""
    run_id = _rid()
    assert await run_repo.create_run(run_id, _spec()) is None

    for expected_idx in range(3):
        idx = await step_repo.next_step_idx(run_id)
        assert idx == expected_idx
        err = await step_repo.append_step(
            run_id, idx, StepKind.NORMALIZE, _step_input(StepKind.NORMALIZE)
        )
        assert err is None

    steps = await step_repo.list_steps(run_id)
    assert isinstance(steps, list)
    assert [s.step_idx for s in steps] == [0, 1, 2]


async def test_set_run_status(run_repo):
    """set_run_status is the ONLY allowed mutation on run rows."""
    run_id = _rid()
    assert await run_repo.create_run(run_id, _spec()) is None

    assert await run_repo.set_run_status(run_id, RunStatus.RUNNING) is None
    run = await run_repo.get_run(run_id)
    assert run is not None and run.status == RunStatus.RUNNING


async def test_set_run_status_missing_run_returns_err(run_repo):
    err = await run_repo.set_run_status("missing-run-id-never-inserted", RunStatus.RUNNING)
    assert isinstance(err, Err)
    assert err.kind == Kind.DB


async def test_step_repo_has_no_update(step_repo):
    """Append-only guard: StepRepo exposes no update_step method."""
    assert not hasattr(step_repo, "update_step")
    assert not hasattr(step_repo, "set_step_status")


async def test_step_with_output_has_ended_at(run_repo, step_repo, db_session):
    """Steps with output_env have ended_at set; in-flight steps (no output) have ended_at=None."""
    from sqlalchemy import select

    run_id = _rid()
    assert await run_repo.create_run(run_id, _spec()) is None

    out_env = pack_stored(
        STEP_SPEC_ID, STEP_SPEC_V, StepSpec(kind=StepKind.NORMALIZE, data={"done": True})
    )
    assert (
        await step_repo.append_step(
            run_id, 0, StepKind.NORMALIZE, _step_input(StepKind.NORMALIZE), out_env
        )
        is None
    )
    assert (
        await step_repo.append_step(
            run_id, 1, StepKind.MODEL_CALL, _step_input(StepKind.MODEL_CALL)
        )
        is None
    )

    rows = (
        (
            await db_session.execute(
                select(StepRow).where(StepRow.run_id == run_id).order_by(StepRow.step_idx)
            )
        )
        .scalars()
        .all()
    )
    assert rows[0].ended_at is not None  # has output
    assert rows[1].ended_at is None  # no output yet
