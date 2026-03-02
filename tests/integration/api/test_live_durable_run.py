"""Integration: real DBOS durable path should never fail with transport-level duplicate-registration 500s."""

from __future__ import annotations

import os
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic_ai.models.test import TestModel

from infra.dbos.agents import _clear_durable_agent_cache
from infra.settings import get_settings

pytestmark = pytest.mark.skipif(
    not os.environ.get("DBOS_SYSTEM_DATABASE_URL"),
    reason="DBOS_SYSTEM_DATABASE_URL not set; skip live durable path test",
)


@pytest.fixture
def _stable_test_model(monkeypatch):
    """Patch gateway build_agent to deterministic TestModel output (no external provider dependency)."""
    import infra.model.pydantic_ai_gateway as gateway_mod

    original = gateway_mod.build_agent

    def _patched_build_agent(
        model_id: str = "openai:gpt-4.1-mini",
        retries: int = 0,
        *,
        model: object | None = None,
        with_lookup: bool = True,
    ):
        return original(
            model_id,
            retries,
            model=TestModel(custom_output_args={"answer": "deterministic durable answer"}),
            with_lookup=False,
        )

    monkeypatch.setenv("MODEL_ID", "test")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setattr(gateway_mod, "build_agent", _patched_build_agent)
    _clear_durable_agent_cache()
    get_settings.cache_clear()
    yield
    _clear_durable_agent_cache()
    get_settings.cache_clear()


async def test_live_post_replay_fork_use_durable_path_without_duplicate_registration_500(
    _stable_test_model,
) -> None:
    from api.main import create_app

    app = create_app()
    run_id = str(uuid.uuid4())

    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        post = await client.post(
            "/runs",
            json={"run_id": run_id, "user_text": "explain deterministic replay"},
        )
        assert post.status_code == 201, post.text
        post_body = post.json()
        assert post_body["run_id"] == run_id
        assert post_body["status"] in {"DONE", "ERR"}

        run_view = await client.get(f"/runs/{run_id}")
        assert run_view.status_code == 200, run_view.text
        assert run_view.json()["status"] in {"DONE", "ERR"}

        replay = await client.post(
            f"/admin/runs/{run_id}/replay",
            json={"run_id": run_id, "from_step_idx": 0, "mode": "live"},
        )
        assert replay.status_code == 202, replay.text

        fork = await client.post(
            "/admin/runs/fork",
            json={"source_run_id": run_id, "from_step_idx": 0},
        )
        assert fork.status_code == 202, fork.text
