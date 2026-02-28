"""Create target Postgres databases if missing. Provisions both app DB and DBOS system DB."""

from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass
from urllib.parse import SplitResult, urlsplit, urlunsplit

import asyncpg

from infra.settings import load_dotenv


@dataclass(frozen=True)
class DbTarget:
    admin_url: str
    database: str


def _parse_target(raw: str) -> DbTarget:
    normalized = raw.replace("+asyncpg", "")
    parts = urlsplit(normalized)
    if parts.scheme not in {"postgresql", "postgres"}:
        raise SystemExit(f"unsupported DB URL scheme: {parts.scheme!r}")
    database = parts.path.lstrip("/")
    if not database:
        raise SystemExit(f"DB URL must include a database name: {raw!r}")
    admin_parts = SplitResult(
        scheme=parts.scheme,
        netloc=parts.netloc,
        path="/postgres",
        query=parts.query,
        fragment=parts.fragment,
    )
    return DbTarget(admin_url=urlunsplit(admin_parts), database=database)


def _targets_from_env() -> list[DbTarget]:
    load_dotenv()
    targets: list[DbTarget] = []

    app_url = os.environ.get("DATABASE_URL")
    if not app_url:
        raise SystemExit("DATABASE_URL is required")
    targets.append(_parse_target(app_url))

    sys_url = os.environ.get("DBOS_SYSTEM_DATABASE_URL")
    if sys_url:
        targets.append(_parse_target(sys_url))

    return targets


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


async def _bootstrap_all(targets: list[DbTarget]) -> None:
    for target in targets:
        await _ensure_database(target)


def main() -> None:
    asyncio.run(_bootstrap_all(_targets_from_env()))


if __name__ == "__main__":
    main()
