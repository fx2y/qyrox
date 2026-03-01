"""Integration tests: admin routes for replay/fork/get (C2D).

Uses FakeDurableRunner to avoid DBOS system DB dependency.
"""

from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from contracts.agent import RunOutput
from contracts.base import ContractMeta
from contracts.errors import Blame, Err, Kind
from contracts.run import RunSpec, RunStatus

_AGENT_META = ContractMeta(id="agent", v=1)
_OK_OUTPUT = RunOutput(meta=_AGENT_META, answer="test answer")


class _FakeDurableRunner:
    def __init__(self, result: RunOutput | Err) -> None:
        self._result = result
        self.replay_calls: list[tuple[str, int, str]] = []

    async def submit(self, run_id: str, inp) -> RunOutput | Err:
        return self._result

    async def replay(self, run_id: str, from_step: int, mode="live") -> RunOutput | Err:
        self.replay_calls.append((run_id, from_step, mode))
        return self._result

    async def fork(self, source_run_id: str, from_step: int, new_run_id: str) -> RunOutput | Err:
        return self._result


def _make_app(durable_runner, session_factory):
    from api.deps import get_durable_runner, get_session
    from api.main import create_app

    app = create_app()
    app.state.session_factory = session_factory

    async def _override_session():
        async with session_factory() as session, session.begin():
            yield session

    app.dependency_overrides[get_session] = _override_session
    app.dependency_overrides[get_durable_runner] = lambda: durable_runner
    return app


@pytest.fixture
def session_factory(db_engine):
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    return async_sessionmaker(db_engine, expire_on_commit=False, class_=AsyncSession)


@pytest.fixture
async def seeded_run(db_engine, session_factory):
    """Insert a DONE run row for admin tests."""
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    from infra.repos.run_repo import RunRepo

    run_id = str(uuid.uuid4())
    factory = async_sessionmaker(db_engine, expire_on_commit=False, class_=AsyncSession)
    async with factory() as session, session.begin():
        repo = RunRepo(session)
        await repo.create_run(run_id, RunSpec(user_text="test question"))
        await repo.set_run_status(run_id, RunStatus.DONE)
    return run_id


async def test_admin_get_run_returns_run_view(session_factory, seeded_run):
    """GET /admin/runs/{run_id} returns run state."""
    app = _make_app(_FakeDurableRunner(_OK_OUTPUT), session_factory)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        resp = await c.get(f"/admin/runs/{seeded_run}")

    assert resp.status_code == 200
    body = resp.json()
    assert body["run_id"] == seeded_run
    assert body["status"] == RunStatus.DONE


async def test_admin_get_run_404_for_missing(session_factory):
    """GET /admin/runs/{run_id} returns 404 for unknown run."""
    app = _make_app(_FakeDurableRunner(_OK_OUTPUT), session_factory)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        resp = await c.get("/admin/runs/nonexistent-run-id")

    assert resp.status_code == 404


async def test_admin_replay_returns_202(session_factory, seeded_run):
    """POST /admin/runs/{run_id}/replay returns 202 on success."""
    runner = _FakeDurableRunner(_OK_OUTPUT)
    app = _make_app(runner, session_factory)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        resp = await c.post(
            f"/admin/runs/{seeded_run}/replay",
            json={"run_id": seeded_run, "from_step_idx": 0, "mode": "freeze"},
        )

    assert resp.status_code == 202
    assert runner.replay_calls == [(seeded_run, 0, "freeze")]
    body = resp.json()
    assert body["run_id"] == seeded_run
    assert body["status"] == RunStatus.DONE


async def test_admin_replay_from_node_maps_to_step(session_factory, seeded_run):
    runner = _FakeDurableRunner(_OK_OUTPUT)
    app = _make_app(runner, session_factory)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        resp = await c.post(
            f"/admin/runs/{seeded_run}/replay",
            json={"run_id": seeded_run, "from_step_idx": 0, "from_node_idx": 2, "mode": "freeze"},
        )

    assert resp.status_code == 202
    assert runner.replay_calls == [(seeded_run, 4, "freeze")]  # node2 + preamble(2)


async def test_admin_replay_rejects_path_body_run_id_mismatch(session_factory, seeded_run):
    app = _make_app(_FakeDurableRunner(_OK_OUTPUT), session_factory)
    other = str(uuid.uuid4())

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        resp = await c.post(
            f"/admin/runs/{seeded_run}/replay",
            json={"run_id": other, "from_step_idx": 0},
        )

    assert resp.status_code == 422


async def test_admin_replay_rejects_path_body_run_id_mismatch_before_provider_preflight(
    session_factory, seeded_run, monkeypatch
):
    from api.deps import get_durable_runner
    from api.main import create_app
    from infra.settings import get_settings

    monkeypatch.setenv("MODEL_ID", "openai:gpt-4.1-mini")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    get_settings.cache_clear()
    get_durable_runner.cache_clear()

    app = create_app()
    app.state.session_factory = session_factory

    async def _override_session():
        async with session_factory() as session, session.begin():
            yield session

    from api.deps import get_session

    app.dependency_overrides[get_session] = _override_session
    other = str(uuid.uuid4())

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        resp = await c.post(
            f"/admin/runs/{seeded_run}/replay",
            json={"run_id": other, "from_step_idx": 0},
        )

    assert resp.status_code == 422


async def test_admin_replay_500_on_runner_err(session_factory, seeded_run):
    """POST .../replay returns 500 when durable runner returns Err."""
    err_runner = _FakeDurableRunner(
        Err(kind=Kind.MODEL, retryable=False, blame=Blame.MODEL, msg="replay failed")
    )
    app = _make_app(err_runner, session_factory)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        resp = await c.post(
            f"/admin/runs/{seeded_run}/replay",
            json={"run_id": seeded_run, "from_step_idx": 0, "mode": "freeze"},
        )

    assert resp.status_code == 500


async def test_admin_fork_returns_202(session_factory, seeded_run):
    """POST /admin/runs/fork returns 202 with new run_id."""
    new_id = str(uuid.uuid4())
    app = _make_app(_FakeDurableRunner(_OK_OUTPUT), session_factory)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        resp = await c.post(
            "/admin/runs/fork",
            json={"source_run_id": seeded_run, "from_step_idx": 1, "new_run_id": new_id},
        )

    assert resp.status_code == 202
    body = resp.json()
    assert body["run_id"] == new_id
    assert body["status"] == RunStatus.DONE


async def test_admin_trace_exports_jsonl(session_factory, seeded_run):
    app = _make_app(_FakeDurableRunner(_OK_OUTPUT), session_factory)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        resp = await c.post(f"/admin/runs/{seeded_run}/trace")

    assert resp.status_code == 200
    body = resp.json()
    assert body["run_id"] == seeded_run
    assert body["trace_uri"].startswith("file:")
