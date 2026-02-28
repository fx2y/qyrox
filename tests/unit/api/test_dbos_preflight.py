"""Smoke tests for DBOS preflight in app deps/lifespan."""

from __future__ import annotations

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
