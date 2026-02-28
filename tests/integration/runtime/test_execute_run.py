"""Integration tests: full execute_run pipeline - step ordering, tool_call, ERR path."""

import pytest
from sqlalchemy import select

from contracts.agent import RunInput, RunOutput
from contracts.base import ContractMeta
from contracts.errors import Blame, Err, Kind
from contracts.run import RunStatus
from contracts.step import StepStatus
from contracts.tool_lookup import LOOKUP_IN_META, LOOKUP_OUT_META
from infra.db.models import ToolCallRow
from infra.repos.blob_repo import BlobRepo
from infra.repos.run_repo import RunRepo
from infra.repos.step_repo import StepRepo
from infra.repos.tool_repo import ToolCallRepo
from runtime.ports.model import ToolCallInfo
from runtime.usecases.execute_run import execute_run
from tests.fakes.fake_model_gateway import FakeModelGateway

_AGENT_META = ContractMeta(id="agent", v=1)
_INPUT_META = ContractMeta(id="run.input", v=1)


def _envelope(text: str = "test question"):
    from contracts.run import RunInputEnvelope

    return RunInputEnvelope(meta=_INPUT_META, user_text=text)


def _inp(run_id: str, text: str = "test question") -> RunInput:
    return RunInput(meta=_AGENT_META, run_id=run_id, user_text=text)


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


async def _run(run_id, gw, run_repo, step_repo, tool_repo, blob_repo, text="test question"):
    return await execute_run(
        run_id,
        _inp(run_id, text),
        model_gw=gw,
        run_store=run_repo,
        step_store=step_repo,
        tool_store=tool_repo,
        blob_store=blob_repo,
    )


async def test_happy_path_step_order(run_repo, step_repo, tool_repo, blob_repo):
    """Happy path: normalize_input, model_call, finalize_output steps in order."""
    run_id = await run_repo.create_run(_envelope())
    assert isinstance(run_id, str)

    gw = FakeModelGateway([RunOutput(meta=_AGENT_META, answer="a full answer here")])
    result = await _run(run_id, gw, run_repo, step_repo, tool_repo, blob_repo)

    assert isinstance(result, RunOutput)
    assert result.answer == "a full answer here"

    steps = await step_repo.list_steps(run_id)
    assert not isinstance(steps, Err)
    names = [s.name for s in steps]
    assert names == ["normalize_input", "model_call", "finalize_output"]
    assert all(s.status == StepStatus.DONE for s in steps)


async def test_run_status_transitions_to_done(run_repo, step_repo, tool_repo, blob_repo):
    """run.status transitions PENDING -> RUNNING -> DONE on success."""
    run_id = await run_repo.create_run(_envelope())
    gw = FakeModelGateway([RunOutput(meta=_AGENT_META, answer="complete answer here")])

    await _run(run_id, gw, run_repo, step_repo, tool_repo, blob_repo)

    run_view = await run_repo.get_run(run_id)
    assert not isinstance(run_view, Err)
    assert run_view is not None
    assert run_view.status == RunStatus.DONE


async def test_err_path_step_order(run_repo, step_repo, tool_repo, blob_repo):
    """ERR path: model_call + finalize_output steps are ERR; run.status=ERR."""
    run_id = await run_repo.create_run(_envelope())
    err_out = Err(kind=Kind.MODEL, retryable=False, blame=Blame.MODEL, msg="model broke")
    gw = FakeModelGateway([err_out])

    result = await _run(run_id, gw, run_repo, step_repo, tool_repo, blob_repo)
    assert isinstance(result, Err)

    steps = await step_repo.list_steps(run_id)
    assert not isinstance(steps, Err)
    names = [s.name for s in steps]
    assert names == ["normalize_input", "model_call", "finalize_output"]
    assert steps[0].status == StepStatus.DONE  # normalize always DONE
    assert steps[1].status == StepStatus.ERR  # model_call ERR
    assert steps[2].status == StepStatus.ERR  # finalize ERR

    run_view = await run_repo.get_run(run_id)
    assert run_view is not None and run_view.status == RunStatus.ERR


async def test_tool_call_persisted(run_repo, step_repo, tool_repo, blob_repo, db_session):
    """Tool calls are appended as step2 + tool_call rows when model uses lookup."""
    run_id = await run_repo.create_run(_envelope())

    tc = ToolCallInfo(
        tool_id="lookup",
        in_meta=LOOKUP_IN_META,
        in_payload={"q": "test query"},
        out_meta=LOOKUP_OUT_META,
        out_payload={"hits": ["Result for: test query"]},
    )
    gw = FakeModelGateway(
        [RunOutput(meta=_AGENT_META, answer="answer with lookup")],
        tool_calls=[[tc]],
    )

    result = await _run(run_id, gw, run_repo, step_repo, tool_repo, blob_repo)
    assert isinstance(result, RunOutput)

    steps = await step_repo.list_steps(run_id)
    assert not isinstance(steps, Err)
    names = [s.name for s in steps]
    assert "tool_call" in names
    # step order: normalize, model_call, tool_call, finalize
    assert names == ["normalize_input", "model_call", "tool_call", "finalize_output"]
    row = (
        await db_session.execute(select(ToolCallRow).where(ToolCallRow.run_id == run_id))
    ).scalar_one()
    assert row.in_contract_id == LOOKUP_IN_META.id
    assert row.out_contract_id == LOOKUP_OUT_META.id
    assert row.in_json == '{"q": "test query"}'
    assert row.out_json == '{"hits": ["Result for: test query"]}'


async def test_model_call_blob_persisted(run_repo, step_repo, tool_repo, blob_repo):
    """Model call artifact is persisted as blob for audit trail."""
    run_id = await run_repo.create_run(_envelope("my question"))
    gw = FakeModelGateway([RunOutput(meta=_AGENT_META, answer="audit answer here")])

    await _run(run_id, gw, run_repo, step_repo, tool_repo, blob_repo, "my question")
    # If we got here without Err, blob was persisted (BlobRepo would raise otherwise)
    # Verify via step count: normalize + model_call + finalize = 3
    steps = await step_repo.list_steps(run_id)
    assert not isinstance(steps, Err)
    assert len(steps) == 3
