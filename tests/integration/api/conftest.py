from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.integration.db import db_engine as db_engine_fixture
from tests.integration.db import db_session as db_session_fixture

db_engine = db_engine_fixture
db_session = db_session_fixture

_TRUNCATE_LEDGER_SQL = text("TRUNCATE TABLE artifact, event, step, io_freeze, run")


@pytest.fixture(autouse=True)
async def _clean_api_ledger_tables(db_engine: AsyncEngine) -> None:
    """Force deterministic API integration state regardless of prior live/demo traffic."""
    async with db_engine.begin() as conn:
        await conn.execute(_TRUNCATE_LEDGER_SQL)
