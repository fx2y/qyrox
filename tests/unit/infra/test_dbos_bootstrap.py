"""Smoke tests for DBOS bootstrap helpers."""

from __future__ import annotations

import pytest

from infra.dbos.config import DBOSConfigError, build_dbos_config
from infra.settings import Settings
from scripts.bootstrap_db import _parse_target


class TestParseTarget:
    def test_asyncpg_url_stripped(self) -> None:
        t = _parse_target("postgresql+asyncpg://user:pw@host/mydb")
        assert t.database == "mydb"
        assert "asyncpg" not in t.admin_url
        assert t.admin_url.endswith("/postgres")

    def test_plain_postgres_url(self) -> None:
        t = _parse_target("postgresql://user:pw@host/mydb")
        assert t.database == "mydb"
        assert t.admin_url.endswith("/postgres")

    def test_missing_dbname_raises(self) -> None:
        with pytest.raises(SystemExit):
            _parse_target("postgresql://user:pw@host/")

    def test_bad_scheme_raises(self) -> None:
        with pytest.raises(SystemExit):
            _parse_target("sqlite:///local.db")


class TestBuildDbosConfig:
    def test_valid_config(self) -> None:
        s = Settings(
            dbos_system_database_url="postgresql://postgres:pw@localhost/dbos_sys",
        )
        cfg = build_dbos_config(s)
        assert cfg["name"] == "qyrox"  # type: ignore[typeddict-item]
        assert cfg["system_database_url"] == "postgresql://postgres:pw@localhost/dbos_sys"  # type: ignore[typeddict-item]

    def test_asyncpg_sys_url_raises(self) -> None:
        s = Settings(
            dbos_system_database_url="postgresql+asyncpg://postgres:pw@localhost/dbos_sys",
        )
        with pytest.raises(DBOSConfigError, match="asyncpg"):
            build_dbos_config(s)

    def test_empty_sys_url_raises(self) -> None:
        s = Settings(dbos_system_database_url="")
        with pytest.raises(DBOSConfigError):
            build_dbos_config(s)
