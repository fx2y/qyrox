"""Integration: ledger invariants - migration, insert, append-only, monotonic idx."""

import pytest
from sqlalchemy import select

from contracts.base import ContractMeta
from contracts.errors import Err, Kind
from contracts.run import RunInputEnvelope, RunStatus
from contracts.step import StepState, StepStatus
from contracts.tool_call import ToolCallRecord
from infra.db.models import StepRow
from infra.repos.blob_repo import BlobRepo
from infra.repos.run_repo import RunRepo
from infra.repos.step_repo import StepRepo
from infra.repos.tool_repo import ToolCallRepo


@pytest.fixture
def run_repo(db_session):
    return RunRepo(db_session)


@pytest.fixture
def step_repo(db_session):
    return StepRepo(db_session)


@pytest.fixture
def tool_repo(db_session):
    return ToolCallRepo(db_session)


@pytest.fixture
def blob_repo(db_session):
    return BlobRepo(db_session)


def _envelope() -> RunInputEnvelope:
    return RunInputEnvelope(meta=ContractMeta(id="run.input", v=1), user_text="hello")


def _state(data: dict | None = None) -> StepState:
    return StepState(meta=ContractMeta(id="step", v=1), data=data or {"k": "v"})


async def test_run_step_insert(run_repo, step_repo):
    """create_run then append_step; both persisted and queryable in same session."""
    run_id = await run_repo.create_run(_envelope())
    assert isinstance(run_id, str)

    step_id = await step_repo.append_step(run_id, 0, "init", _state(), StepStatus.DONE)
    assert isinstance(step_id, str)

    run = await run_repo.get_run(run_id)
    assert run is not None and run.status == RunStatus.PENDING

    steps = await step_repo.list_steps(run_id)
    assert isinstance(steps, list) and len(steps) == 1
    assert steps[0].idx == 0 and steps[0].name == "init"


async def test_idx_monotonic(run_repo, step_repo):
    """next_idx returns 0, 1, 2 as steps are appended; list_steps preserves order."""
    run_id = await run_repo.create_run(_envelope())
    assert isinstance(run_id, str)

    for expected_idx in range(3):
        idx = await step_repo.next_idx(run_id)
        assert idx == expected_idx
        result = await step_repo.append_step(run_id, idx, f"step{idx}", _state(), StepStatus.DONE)
        assert isinstance(result, str)

    steps = await step_repo.list_steps(run_id)
    assert isinstance(steps, list)
    assert [s.idx for s in steps] == [0, 1, 2]


async def test_set_run_status(run_repo):
    """set_run_status is the ONLY allowed mutation on run rows."""
    run_id = await run_repo.create_run(_envelope())
    assert isinstance(run_id, str)

    await run_repo.set_run_status(run_id, RunStatus.RUNNING)
    run = await run_repo.get_run(run_id)
    assert run is not None and run.status == RunStatus.RUNNING


async def test_set_run_status_missing_run_returns_err(run_repo):
    err = await run_repo.set_run_status("missing-run", RunStatus.RUNNING)
    assert isinstance(err, Err)
    assert err.kind == Kind.DB


async def test_tool_call_insert(run_repo, step_repo, tool_repo):
    """append_tool_call links to run+step and persists in/out payloads."""
    run_id = await run_repo.create_run(_envelope())
    assert isinstance(run_id, str)
    step_id = await step_repo.append_step(run_id, 0, "s0", _state(), StepStatus.RUNNING)
    assert isinstance(step_id, str)

    from contracts.base import ContractMeta

    record = ToolCallRecord(
        id="tc-001",
        run_id=run_id,
        step_id=step_id,
        tool_id="lookup",
        in_meta=ContractMeta(id="tool.in", v=1),
        in_payload={"q": "test"},
        out_meta=ContractMeta(id="tool.out", v=1),
        out_payload={"result": "ok"},
    )
    tc_id = await tool_repo.append_tool_call(record)
    assert tc_id == "tc-001"


async def test_blob_optional(run_repo, blob_repo):
    """Blob rows are optional; append_blob computes sha256 and size correctly."""
    run_id = await run_repo.create_run(_envelope())
    assert isinstance(run_id, str)

    data = b"hello blob"
    meta = await blob_repo.append_blob(run_id, "text/plain", data)
    assert hasattr(meta, "sha256")
    assert meta.size_bytes == len(data)
    assert meta.run_id == run_id


async def test_step_repo_has_no_update(step_repo):
    """Append-only guard: StepRepo exposes no update_step method."""
    assert not hasattr(step_repo, "update_step")
    assert not hasattr(step_repo, "set_step_status")


async def test_terminal_steps_record_ended_at(run_repo, step_repo, db_session):
    run_id = await run_repo.create_run(_envelope())
    assert isinstance(run_id, str)

    done_step_id = await step_repo.append_step(run_id, 0, "done", _state(), StepStatus.DONE)
    running_step_id = await step_repo.append_step(
        run_id, 1, "running", _state(), StepStatus.RUNNING
    )
    assert isinstance(done_step_id, str)
    assert isinstance(running_step_id, str)

    rows = (
        (
            await db_session.execute(
                select(StepRow)
                .where(StepRow.id.in_([done_step_id, running_step_id]))
                .order_by(StepRow.idx)
            )
        )
        .scalars()
        .all()
    )
    assert rows[0].started_at is not None
    assert rows[0].ended_at == rows[0].started_at
    assert rows[1].started_at is not None
    assert rows[1].ended_at is None
