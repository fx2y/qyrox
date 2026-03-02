"""Unit tests for infra.dbos.agents durable wrapper cache semantics."""

from __future__ import annotations

from infra.dbos import agents as agents_mod


def test_build_durable_agent_caches_by_name(monkeypatch) -> None:
    created_names: list[str] = []

    class _FakeDBOSAgent:
        def __init__(self, wrapped, **kwargs) -> None:
            created_names.append(kwargs["name"])
            self.wrapped = wrapped
            self.kwargs = kwargs

    monkeypatch.setattr(agents_mod, "DBOSAgent", _FakeDBOSAgent)
    agents_mod._clear_durable_agent_cache()
    try:
        first = agents_mod.build_durable_agent(
            object(),
            name="agent_a",
            run_id_resolver=lambda: "run-a",
        )
        second = agents_mod.build_durable_agent(
            object(),
            name="agent_a",
            run_id_resolver=lambda: "run-b",
        )
    finally:
        agents_mod._clear_durable_agent_cache()

    assert first is second
    assert created_names == ["agent_a"]


def test_build_durable_agent_cache_isolated_per_name(monkeypatch) -> None:
    created_names: list[str] = []

    class _FakeDBOSAgent:
        def __init__(self, wrapped, **kwargs) -> None:
            created_names.append(kwargs["name"])
            self.wrapped = wrapped
            self.kwargs = kwargs

    monkeypatch.setattr(agents_mod, "DBOSAgent", _FakeDBOSAgent)
    agents_mod._clear_durable_agent_cache()
    try:
        first = agents_mod.build_durable_agent(
            object(),
            name="agent_a",
            run_id_resolver=lambda: "run-a",
        )
        second = agents_mod.build_durable_agent(
            object(),
            name="agent_b",
            run_id_resolver=lambda: "run-b",
        )
    finally:
        agents_mod._clear_durable_agent_cache()

    assert first is not second
    assert created_names == ["agent_a", "agent_b"]


def test_resolve_run_id_falls_back_when_missing() -> None:
    assert agents_mod._resolve_run_id(lambda: None) == "run-unknown"
