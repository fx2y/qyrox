"""Create the target Postgres database if missing.

Usage:
    uv run python scripts/bootstrap_db.py

Reads DATABASE_URL from the environment or .env via pydantic-settings loading in shell.
Only supports PostgreSQL URLs because this project is Postgres-first by design.
"""

from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import SplitResult, urlsplit, urlunsplit

import asyncpg


@dataclass(frozen=True)
class DbTarget:
    admin_url: str
    database: str


def _target_from_env() -> DbTarget:
    raw = os.environ.get("DATABASE_URL") or _read_dotenv_value("DATABASE_URL")
    if not raw:
        raise SystemExit("DATABASE_URL is required")

    normalized = raw.replace("+asyncpg", "")
    parts = urlsplit(normalized)
    if parts.scheme not in {"postgresql", "postgres"}:
        raise SystemExit(f"unsupported DATABASE_URL scheme: {parts.scheme}")

    database = parts.path.lstrip("/")
    if not database:
        raise SystemExit("DATABASE_URL must include a database name")

    admin_parts = SplitResult(
        scheme=parts.scheme,
        netloc=parts.netloc,
        path="/postgres",
        query=parts.query,
        fragment=parts.fragment,
    )
    return DbTarget(admin_url=urlunsplit(admin_parts), database=database)


def _read_dotenv_value(key: str) -> str | None:
    env_path = Path(".env")
    if not env_path.exists():
        return None
    for line in env_path.read_text().splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        name, value = stripped.split("=", 1)
        if name.strip() == key:
            return value.strip()
    return None


async def _ensure_database(target: DbTarget) -> None:
    conn = await asyncpg.connect(target.admin_url)
    try:
        exists = await conn.fetchval(
            "select 1 from pg_database where datname = $1",
            target.database,
        )
        if exists:
            print(f"db ok: {target.database}")
            return
        safe_name = target.database.replace('"', '""')
        await conn.execute(f'create database "{safe_name}"')
        print(f"db created: {target.database}")
    finally:
        await conn.close()


def main() -> None:
    asyncio.run(_ensure_database(_target_from_env()))


if __name__ == "__main__":
    main()
