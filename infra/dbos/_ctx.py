"""Module-level session factory for DBOS steps (no request context available).

Call `init(factory)` before DBOS.launch(). Steps call `session_ctx()` to get a
session-scoped DB session with auto-begin/commit.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

_factory: async_sessionmaker[AsyncSession] | None = None


def init(factory: async_sessionmaker[AsyncSession]) -> None:
    """Set the module-level session factory. Must be called before DBOS.launch()."""
    global _factory
    _factory = factory


@asynccontextmanager
async def session_ctx() -> AsyncIterator[AsyncSession]:
    """Yield a transactional session. Raises RuntimeError if not initialized."""
    if _factory is None:
        raise RuntimeError("infra.dbos._ctx not initialized; call init() before DBOS.launch()")
    async with _factory() as session, session.begin():
        yield session
