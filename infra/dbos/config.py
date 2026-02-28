"""DBOS config factory. Reads infra.settings; never reads env vars directly."""

from __future__ import annotations

from dbos import DBOSConfig

from infra.settings import Settings


class DBOSConfigError(Exception):
    """Raised when DBOS config is missing or malformed."""


def build_dbos_config(settings: Settings) -> DBOSConfig:
    """Build a DBOSConfig TypedDict from validated Settings.

    Requires dbos_system_database_url to be a plain psycopg/sync URL
    (no +asyncpg scheme). Application DB is left unset so DBOS uses
    its own connection pool independently from the app's asyncpg pool.
    """
    sys_url = settings.dbos_system_database_url
    if not sys_url:
        raise DBOSConfigError("DBOS_SYSTEM_DATABASE_URL is required")
    if "+asyncpg" in sys_url:
        raise DBOSConfigError(
            "DBOS system DB URL must be a plain psycopg URL (no +asyncpg): "
            f"{sys_url!r}"
        )
    return DBOSConfig(
        name="qyrox",
        system_database_url=sys_url,
    )
