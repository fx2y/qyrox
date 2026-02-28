"""Integration: execute_run pipeline - step ordering, tool_call, ERR path (C2B)."""

import uuid

import pytest

from contracts.agent import RunInput, RunOutput
from contracts.base import ContractMeta
from contracts.errors import Blame, Err, Kind
from contracts.run import RunSpec, RunStatus
from contracts.step import StepKind
from contracts.tool_lookup import LOOKUP_IN_META, LOOKUP_OUT_META
from infra.repos.artifact_repo import ArtifactRepo
from infra.repos.event_repo import EventRepo
from infra.repos.run_repo import RunRepo
from infra.repos.step_repo import StepRepo
from runtime.ports.model import ToolCallInfo
from runtime.usecases.execute_run import execute_run
from tests.fakes.fake_model_gateway import FakeModelGateway

_AGENT_META = ContractMeta(id="agent", v=1)


def _rid() -> str:
    return str(uuid.uuid4())


def _spec() -> RunSpec:
    return RunSpec(user_text="test question")


def _inp(run_id: str, text: str = "test question") -> RunInput:
    return RunInput(meta=_AGENT_META, run_id=run_id, user_text=text)


@pytest.fixture
def run_repo(db_session):
    return RunRepo(db_session)


@pytest.fixture
def step_repo(db_session):
    return StepRepo(db_session)


@pytest.fixture
def event_repo(db_session):
    return EventRepo(db_session)


@pytest.fixture
def artifact_repo(db_session):
    return ArtifactRepo(db_session)


async def _run(run_id, gw, run_repo, step_repo, event_repo, artifact_repo, text="test question"):
    return await execute_run(
        run_id,
        _inp(run_id, text),
        model_gw=gw,
        run_store=run_repo,
        step_store=step_repo,
        event_store=event_repo,
        artifact_store=artifact_repo,
    )


async def test_happy_path_step_order(run_repo, step_repo, event_repo, artifact_repo):
    """Happy path: normalize, model_call, finalize steps in order."""
    run_id = _rid()
    assert await run_repo.create_run(run_id, _spec()) is None

    gw = FakeModelGateway([RunOutput(meta=_AGENT_META, answer="a full answer here")])
    result = await _run(run_id, gw, run_repo, step_repo, event_repo, artifact_repo)

    assert isinstance(result, RunOutput)
    assert result.answer == "a full answer here"

    steps = await step_repo.list_steps(run_id)
    assert not isinstance(steps, Err)
    kinds = [s.kind for s in steps]
    assert kinds == [StepKind.NORMALIZE, StepKind.MODEL_CALL, StepKind.FINALIZE]


async def test_run_status_transitions_to_done(run_repo, step_repo, event_repo, artifact_repo):
    """run.status: PENDING → RUNNING → DONE on success."""
    run_id = _rid()
    assert await run_repo.create_run(run_id, _spec()) is None
    gw = FakeModelGateway([RunOutput(meta=_AGENT_META, answer="complete answer here")])

    await _run(run_id, gw, run_repo, step_repo, event_repo, artifact_repo)

    run_view = await run_repo.get_run(run_id)
    assert run_view is not None and not isinstance(run_view, Err)
    assert run_view.status == RunStatus.DONE


async def test_err_path_run_status_err(run_repo, step_repo, event_repo, artifact_repo):
    """ERR path: model call fails → result is Err, run.status=ERR."""
    run_id = _rid()
    assert await run_repo.create_run(run_id, _spec()) is None
    err_out = Err(kind=Kind.MODEL, retryable=False, blame=Blame.MODEL, msg="model broke")
    gw = FakeModelGateway([err_out])

    result = await _run(run_id, gw, run_repo, step_repo, event_repo, artifact_repo)
    assert isinstance(result, Err)

    run_view = await run_repo.get_run(run_id)
    assert run_view is not None and not isinstance(run_view, Err)
    assert run_view.status == RunStatus.ERR


async def test_tool_call_step_appended(run_repo, step_repo, event_repo, artifact_repo):
    """Tool calls produce step with TOOL_CALL kind + artifact."""
    run_id = _rid()
    assert await run_repo.create_run(run_id, _spec()) is None

    tc = ToolCallInfo(
        tool_id="lookup",
        in_meta=LOOKUP_IN_META,
        in_payload={"q": "test query"},
        out_meta=LOOKUP_OUT_META,
        out_payload={"hits": ["Result"]},
    )
    gw = FakeModelGateway(
        [RunOutput(meta=_AGENT_META, answer="answer with lookup")],
        tool_calls=[[tc]],
    )

    result = await _run(run_id, gw, run_repo, step_repo, event_repo, artifact_repo)
    assert isinstance(result, RunOutput)

    steps = await step_repo.list_steps(run_id)
    assert not isinstance(steps, Err)
    kinds = [s.kind for s in steps]
    assert kinds == [StepKind.NORMALIZE, StepKind.MODEL_CALL, StepKind.TOOL_CALL, StepKind.FINALIZE]


async def test_events_appended(run_repo, step_repo, event_repo, artifact_repo):
    """run.started and run.done events are appended to event table."""
    run_id = _rid()
    assert await run_repo.create_run(run_id, _spec()) is None
    gw = FakeModelGateway([RunOutput(meta=_AGENT_META, answer="answer")])

    await _run(run_id, gw, run_repo, step_repo, event_repo, artifact_repo)

    events = await event_repo.fetch_events_after(run_id, after_seq=-1)
    assert not isinstance(events, Err)
    types = [e.type for e in events]
    assert "run.started" in types
    assert "run.done" in types


async def test_model_audit_artifact_created(
    run_repo, step_repo, event_repo, artifact_repo, db_session
):
    """Model call artifact created in artifact table."""
    from sqlalchemy import select

    from infra.db.models import ArtifactRow

    run_id = _rid()
    assert await run_repo.create_run(run_id, _spec()) is None
    gw = FakeModelGateway(
        [RunOutput(meta=_AGENT_META, answer="audit answer")],
        raw_json=['{"messages":["raw"]}'],
        model_id="fake-model",
    )

    await _run(run_id, gw, run_repo, step_repo, event_repo, artifact_repo)

    rows = (
        (await db_session.execute(select(ArtifactRow).where(ArtifactRow.run_id == run_id)))
        .scalars()
        .all()
    )
    assert len(rows) >= 1  # at least model audit artifact
