"""Integration tests: model-call artifact persistence via blob store."""

import json

import pytest
from sqlalchemy import select

from contracts.agent import RunInput, RunOutput
from contracts.base import ContractMeta
from contracts.errors import Blame, Err, Kind
from infra.db.models import BlobRow
from infra.repos.blob_repo import BlobRepo
from infra.repos.run_repo import RunRepo
from infra.repos.step_repo import StepRepo
from infra.repos.tool_repo import ToolCallRepo
from runtime.usecases.execute_run import execute_run, persist_model_call
from tests.fakes.fake_model_gateway import FakeModelGateway

_META = ContractMeta(id="agent", v=1)


def _envelope():
    from contracts.run import RunInputEnvelope

    return RunInputEnvelope(meta=ContractMeta(id="run.input", v=1), user_text="test")


@pytest.fixture
def run_repo(db_session):
    return RunRepo(db_session)


@pytest.fixture
def blob_repo(db_session):
    return BlobRepo(db_session)


@pytest.fixture
def step_repo(db_session):
    return StepRepo(db_session)


@pytest.fixture
def tool_repo(db_session):
    return ToolCallRepo(db_session)


async def test_model_artifacts_persisted(run_repo, blob_repo):
    """persist_model_call stores a readable ModelCallRecord blob."""
    run_id = await run_repo.create_run(_envelope())
    assert isinstance(run_id, str)

    result = RunOutput(meta=_META, answer="this is the answer")
    blob_meta = await persist_model_call(
        blob_repo,
        run_id=run_id,
        step_id=None,
        model_id="test-model",
        prompt="what is the answer?",
        result=result,
    )
    assert not isinstance(blob_meta, Err)
    assert blob_meta.run_id == run_id
    assert blob_meta.mime.startswith("application/json")


async def test_error_artifacts_persisted(run_repo, blob_repo):
    """persist_model_call stores Err in blob when model call fails."""
    run_id = await run_repo.create_run(_envelope())
    assert isinstance(run_id, str)

    err = Err(kind=Kind.MODEL, retryable=False, blame=Blame.MODEL, msg="model timeout")
    blob_meta = await persist_model_call(
        blob_repo,
        run_id=run_id,
        step_id=None,
        model_id="test-model",
        prompt="what is the answer?",
        result=err,
    )
    assert not isinstance(blob_meta, Err)


async def test_execute_run_persists_and_returns(run_repo, blob_repo, step_repo, tool_repo):
    """execute_run full pipeline persists steps and returns output."""
    run_id = await run_repo.create_run(_envelope())
    assert isinstance(run_id, str)

    good_output = RunOutput(meta=_META, answer="complete answer here")
    gw = FakeModelGateway([good_output])
    inp = RunInput(meta=_META, run_id=run_id, user_text="test prompt")

    result = await execute_run(
        run_id,
        inp,
        model_gw=gw,
        run_store=run_repo,
        step_store=step_repo,
        tool_store=tool_repo,
        blob_store=blob_repo,
    )
    assert isinstance(result, RunOutput)
    assert result.answer == "complete answer here"
    assert len(gw.calls) == 1


async def test_execute_run_err_is_persisted(run_repo, blob_repo, step_repo, tool_repo):
    """execute_run persists Err artifact when gateway fails."""
    run_id = await run_repo.create_run(_envelope())
    assert isinstance(run_id, str)

    err_output = Err(kind=Kind.MODEL, retryable=False, blame=Blame.MODEL, msg="timeout")
    gw = FakeModelGateway([err_output])
    inp = RunInput(meta=_META, run_id=run_id, user_text="test prompt")

    result = await execute_run(
        run_id,
        inp,
        model_gw=gw,
        run_store=run_repo,
        step_store=step_repo,
        tool_store=tool_repo,
        blob_store=blob_repo,
    )
    assert isinstance(result, Err)
    assert result.msg == "timeout"


async def test_execute_run_persists_raw_model_json(
    run_repo, blob_repo, step_repo, tool_repo, db_session
):
    run_id = await run_repo.create_run(_envelope())
    assert isinstance(run_id, str)

    gw = FakeModelGateway(
        [RunOutput(meta=_META, answer="complete answer here")],
        raw_json=['{"messages":["raw trace"]}'],
        model_id="fake-model",
    )
    inp = RunInput(meta=_META, run_id=run_id, user_text="test prompt")

    result = await execute_run(
        run_id,
        inp,
        model_gw=gw,
        run_store=run_repo,
        step_store=step_repo,
        tool_store=tool_repo,
        blob_store=blob_repo,
    )
    assert isinstance(result, RunOutput)

    row = (await db_session.execute(select(BlobRow).where(BlobRow.run_id == run_id))).scalar_one()
    payload = json.loads(row.data.decode())
    assert payload["raw_json"] == '{"messages":["raw trace"]}'
    assert payload["model_id"] == "fake-model"
    assert payload["parsed"]["answer"] == "complete answer here"
