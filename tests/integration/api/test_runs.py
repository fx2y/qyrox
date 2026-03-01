"""Integration tests: POST /runs and GET /runs/{id} API routes (C2C).

POST /runs now delegates to DurableRunner; tests override get_durable_runner.
run_id (not id) in response body. RunCreateBody supports optional run_id.
"""

from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from contracts.agent import RunInput, RunOutput
from contracts.base import ContractMeta
from contracts.errors import Blame, Err, Kind
from contracts.run import RunStatus

_AGENT_META = ContractMeta(id="agent", v=1)


class _FakeDurableRunner:
    """Test double for DurableRunner: replays preset outputs in order."""

    def __init__(self, outputs: list[RunOutput | Err]) -> None:
        self._outputs = outputs
        self._idx = 0

    async def submit(self, run_id: str, inp: RunInput) -> RunOutput | Err:
        result = self._outputs[self._idx]
        self._idx = min(self._idx + 1, len(self._outputs) - 1)
        return result

    async def replay(self, run_id: str, from_step: int, mode="live") -> RunOutput | Err:
        return self._outputs[-1]

    async def fork(self, source_run_id: str, from_step: int, new_run_id: str) -> RunOutput | Err:
        return self._outputs[-1]


def _make_app(runner: _FakeDurableRunner, session_factory):
    """Create test app with durable_runner + session_factory overrides."""
    from api.deps import get_durable_runner, get_session
    from api.main import create_app

    app = create_app()
    app.state.session_factory = session_factory

    async def _override_session():
        async with session_factory() as session, session.begin():
            yield session

    app.dependency_overrides[get_session] = _override_session
    app.dependency_overrides[get_durable_runner] = lambda: runner
    return app


@pytest.fixture
def session_factory(db_engine):
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    return async_sessionmaker(db_engine, expire_on_commit=False, class_=AsyncSession)


async def test_post_runs_happy_path(session_factory):
    """POST /runs returns 201 with run_id and DONE status."""
    runner = _FakeDurableRunner([RunOutput(meta=_AGENT_META, answer="the full answer here")])
    app = _make_app(runner, session_factory)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post("/runs", json={"user_text": "what is 2+2?"})

    assert resp.status_code == 201
    body = resp.json()
    assert "run_id" in body
    assert body["status"] == RunStatus.DONE


async def test_post_runs_err_path(session_factory):
    """POST /runs with failing model returns 201 with ERR status."""
    err_out = Err(kind=Kind.MODEL, retryable=False, blame=Blame.MODEL, msg="model down")
    runner = _FakeDurableRunner([err_out])
    app = _make_app(runner, session_factory)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post("/runs", json={"user_text": "will fail"})

    assert resp.status_code == 201
    assert resp.json()["status"] == RunStatus.ERR


async def test_get_run_after_post(session_factory):
    """GET /runs/{run_id} returns run with correct status after POST completes."""
    runner = _FakeDurableRunner([RunOutput(meta=_AGENT_META, answer="answer for get test")])
    app = _make_app(runner, session_factory)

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

    runner = _FakeDurableRunner([RunOutput(meta=_AGENT_META, answer="deterministic answer")])
    app = _make_app(runner, session_factory)

    explicit_id = str(uuid.uuid4())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post("/runs", json={"user_text": "q", "run_id": explicit_id})

    assert resp.status_code == 201
    assert resp.json()["run_id"] == explicit_id


async def test_get_run_not_found(session_factory):
    """GET /runs/{run_id} returns 404 for unknown run_id."""
    runner = _FakeDurableRunner([RunOutput(meta=_AGENT_META, answer="irrelevant")])
    app = _make_app(runner, session_factory)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get("/runs/00000000-0000-0000-0000-000000000000")

    assert resp.status_code == 404


async def test_post_runs_duplicate_run_id_is_idempotent(session_factory):
    runner = _FakeDurableRunner([RunOutput(meta=_AGENT_META, answer="ok")])
    app = _make_app(runner, session_factory)
    run_id = str(uuid.uuid4())

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        first = await client.post("/runs", json={"user_text": "q1", "run_id": run_id})
        second = await client.post("/runs", json={"user_text": "q1", "run_id": run_id})

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["run_id"] == run_id
    assert second.json()["run_id"] == run_id


async def test_post_runs_db_err_from_runner_fails_closed_500(session_factory):
    db_err = Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg="dbos down")
    runner = _FakeDurableRunner([db_err])
    app = _make_app(runner, session_factory)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post("/runs", json={"user_text": "q"})

    assert resp.status_code == 500


async def test_post_runs_phase3_status_persist_failure_is_500(session_factory, monkeypatch):
    """Phase-3 set_run_status fault must fail closed (never 201 partial)."""
    runner = _FakeDurableRunner([RunOutput(meta=_AGENT_META, answer="ok")])
    app = _make_app(runner, session_factory)

    async def _fail_set_run_status(self, run_id: str, status: RunStatus):
        return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg="phase3 persist failed")

    monkeypatch.setattr("api.routes.runs.RunRepo.set_run_status", _fail_set_run_status)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post("/runs", json={"user_text": "q"})

    assert resp.status_code == 500


async def test_get_runs_list_empty(session_factory):
    """GET /runs returns empty list when no runs exist."""
    runner = _FakeDurableRunner([])
    app = _make_app(runner, session_factory)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get("/runs")

    assert resp.status_code == 200
    body = resp.json()
    assert body["items"] == []
    assert body["next_cursor"] is None


async def test_get_runs_list_after_post(session_factory):
    """GET /runs returns the created run in the list."""
    runner = _FakeDurableRunner([RunOutput(meta=_AGENT_META, answer="ok")])
    app = _make_app(runner, session_factory)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        post_resp = await client.post("/runs", json={"user_text": "hello"})
        run_id = post_resp.json()["run_id"]
        list_resp = await client.get("/runs")

    assert list_resp.status_code == 200
    items = list_resp.json()["items"]
    assert any(item["run_id"] == run_id for item in items)


async def test_get_runs_list_status_filter(session_factory):
    """GET /runs?status=DONE filters to only DONE runs."""
    runner = _FakeDurableRunner([RunOutput(meta=_AGENT_META, answer="ok")])
    app = _make_app(runner, session_factory)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await client.post("/runs", json={"user_text": "q"})
        resp = await client.get("/runs", params={"status": "DONE"})

    assert resp.status_code == 200
    for item in resp.json()["items"]:
        assert item["status"] == "DONE"
