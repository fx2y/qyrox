"""Smoke test: generated project core paths are importable and functional."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fastapi.testclient import TestClient


def test_agent_echo() -> None:
    """run_agent returns output for simple prompt."""
    from runtime.agent import run_agent

    from contracts.base import AgentInput

    inp = AgentInput(prompt="hello")
    out = run_agent(inp)
    assert out.answer
    assert out.run_id


def test_api_health(test_client: TestClient) -> None:
    resp = test_client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_api_run(test_client: TestClient) -> None:
    resp = test_client.post("/run", json={"prompt": "hi"})
    assert resp.status_code == 200
    data = resp.json()
    assert "answer" in data
    assert "run_id" in data
