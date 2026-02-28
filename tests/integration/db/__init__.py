"""DB integration test fixtures: engine + session with per-test rollback."""

import os
from collections.abc import AsyncIterator

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@localhost/agent",
)


@pytest.fixture
async def db_engine() -> AsyncIterator[AsyncEngine]:
    """Function-scoped engine so each test gets a fresh pool on its event loop."""
    engine = create_async_engine(DATABASE_URL)
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
            run_tbl = await conn.execute(text("SELECT to_regclass('public.run')"))
            if run_tbl.scalar_one_or_none() is None:
                pytest.skip(
                    "Integration DB not bootstrapped (missing public.run). "
                    "Run `make bootstrap` to create/migrate test tables."
                )
    except Exception as exc:  # pragma: no cover - environment-dependent guard
        pytest.skip(f"Integration DB unavailable at {DATABASE_URL!r}: {exc}")
    yield engine
    await engine.dispose()


@pytest.fixture
async def db_session(db_engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    factory = async_sessionmaker(db_engine, expire_on_commit=False, class_=AsyncSession)
    async with factory() as session:
        yield session
        await session.rollback()
