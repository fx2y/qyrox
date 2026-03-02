"""Smoke tests for DBOS preflight in app deps/lifespan."""

from __future__ import annotations

import pytest

from api import main as api_main
from infra.dbos.config import DBOSConfigError, build_dbos_config
from infra.settings import Settings


class TestDbosPreflightOrder:
    """Preflight rejects bad config before any DBOS or DB init."""

    def test_valid_settings_produce_config(self) -> None:
        s = Settings(
            dbos_system_database_url="postgresql://u:p@localhost/sys",
        )
        cfg = build_dbos_config(s)
        assert "system_database_url" in cfg

    def test_missing_sys_url_raises_before_dbos_init(self) -> None:
        s = Settings(dbos_system_database_url="")
        try:
            build_dbos_config(s)
            raise AssertionError("Should have raised")
        except DBOSConfigError:
            pass

    def test_asyncpg_sys_url_raises_before_dbos_init(self) -> None:
        s = Settings(dbos_system_database_url="postgresql+asyncpg://u:p@host/sys")
        try:
            build_dbos_config(s)
            raise AssertionError("Should have raised")
        except DBOSConfigError:
            pass

    def test_create_app_fails_fast_on_bad_dbos_url(self, monkeypatch) -> None:
        monkeypatch.setattr(
            api_main,
            "get_settings",
            lambda: Settings(dbos_system_database_url="postgresql+asyncpg://u:p@host/sys"),
        )
        with pytest.raises(DBOSConfigError):
            api_main.create_app()

    def test_create_app_registers_workflows_before_dbos_constructor(self, monkeypatch) -> None:
        order: list[str] = []

        class _FakeDBOS:
            def __init__(self, *, config: dict[str, object], fastapi: object) -> None:
                _ = (config, fastapi)
                order.append("construct")

        def _register() -> None:
            order.append("register")

        monkeypatch.setattr(api_main, "load_dotenv", lambda: None)
        monkeypatch.setattr(api_main, "configure_logging", lambda: None)
        monkeypatch.setattr(
            api_main,
            "get_settings",
            lambda: Settings(dbos_system_database_url="postgresql://u:p@host/sys"),
        )
        monkeypatch.setattr(
            api_main,
            "build_dbos_config",
            lambda _settings: {"system_database_url": "postgresql://u:p@host/sys"},
        )
        monkeypatch.setattr("infra.dbos.register_workflows", _register)
        monkeypatch.setattr("dbos.DBOS", _FakeDBOS)

        api_main.create_app()
        assert order == ["register", "construct"]
