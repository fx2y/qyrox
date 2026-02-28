"""Integration tests: POST /runs and GET /runs/{id} API routes (C2B).

run_id (not id) in response body. RunCreateBody supports optional run_id.
"""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from contracts.agent import RunOutput
from contracts.base import ContractMeta
from contracts.errors import Blame, Err, Kind
from contracts.run import RunStatus
from tests.fakes.fake_model_gateway import FakeModelGateway

_AGENT_META = ContractMeta(id="agent", v=1)


def _make_app(gw: FakeModelGateway, session_factory):
    """Create test app with model_gw + session_factory overrides."""
    from api.deps import get_model_gateway, get_session
    from api.main import create_app

    app = create_app()
    app.state.session_factory = session_factory

    async def _override_session():
        async with session_factory() as session, session.begin():
            yield session

    app.dependency_overrides[get_session] = _override_session
    app.dependency_overrides[get_model_gateway] = lambda: gw
    return app


@pytest.fixture
def session_factory(db_engine):
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    return async_sessionmaker(db_engine, expire_on_commit=False, class_=AsyncSession)


async def test_post_runs_happy_path(session_factory):
    """POST /runs returns 201 with run_id and DONE status."""
    gw = FakeModelGateway([RunOutput(meta=_AGENT_META, answer="the full answer here")])
    app = _make_app(gw, session_factory)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post("/runs", json={"user_text": "what is 2+2?"})

    assert resp.status_code == 201
    body = resp.json()
    assert "run_id" in body
    assert body["status"] == RunStatus.DONE


async def test_post_runs_err_path(session_factory):
    """POST /runs with failing model returns 201 with ERR status."""
    err_out = Err(kind=Kind.MODEL, retryable=False, blame=Blame.MODEL, msg="model down")
    gw = FakeModelGateway([err_out])
    app = _make_app(gw, session_factory)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post("/runs", json={"user_text": "will fail"})

    assert resp.status_code == 201
    assert resp.json()["status"] == RunStatus.ERR


async def test_get_run_after_post(session_factory):
    """GET /runs/{run_id} returns run with correct status after POST completes."""
    gw = FakeModelGateway([RunOutput(meta=_AGENT_META, answer="answer for get test")])
    app = _make_app(gw, session_factory)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        post_resp = await client.post("/runs", json={"user_text": "test question"})
        run_id = post_resp.json()["run_id"]
        get_resp = await client.get(f"/runs/{run_id}")

    assert get_resp.status_code == 200
    assert get_resp.json()["run_id"] == run_id
    assert get_resp.json()["status"] == RunStatus.DONE


async def test_post_runs_caller_supplied_run_id(session_factory):
    """POST /runs with explicit run_id echoes it back in response."""
    import uuid

    gw = FakeModelGateway([RunOutput(meta=_AGENT_META, answer="deterministic answer")])
    app = _make_app(gw, session_factory)

    explicit_id = str(uuid.uuid4())  # unique per run — integration tests commit
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post("/runs", json={"user_text": "q", "run_id": explicit_id})

    assert resp.status_code == 201
    assert resp.json()["run_id"] == explicit_id


async def test_get_run_not_found(session_factory):
    """GET /runs/{run_id} returns 404 for unknown run_id."""
    gw = FakeModelGateway([RunOutput(meta=_AGENT_META, answer="irrelevant")])
    app = _make_app(gw, session_factory)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get("/runs/00000000-0000-0000-0000-000000000000")

    assert resp.status_code == 404
