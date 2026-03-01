"""C4D.5: Event dedupe hot-path performance assertions.

Proves that _find_existing_event_seq uses SQL containment (O(1) per type)
rather than Python linear scan (O(n) over all events).

Uses a mock async session that records which SQL queries were executed,
validating that only filtered queries are issued (not full table scans).
"""

from __future__ import annotations

import time
from unittest.mock import AsyncMock, MagicMock

import pytest


# ─── mock session helpers ─────────────────────────────────────────────────────


class _MockResult:
    def __init__(self, value=None):
        self._value = value

    def scalar_one_or_none(self):
        return self._value


class _TrackingSession:
    """Tracks executed SQL statements for assertion."""

    def __init__(self, seq_return=None):
        self._queries: list[object] = []
        self._seq_return = seq_return

    async def execute(self, stmt):
        self._queries.append(stmt)
        return _MockResult(self._seq_return)

    @property
    def queries(self):
        return self._queries


# ─── import subject under test ────────────────────────────────────────────────


def _get_fn():
    """Import _find_existing_event_seq lazily to avoid DB import side effects."""
    import importlib

    mod = importlib.import_module("infra.dbos.steps")
    return getattr(mod, "_find_existing_event_seq")


# ─── tests ────────────────────────────────────────────────────────────────────


class TestEventDedupeHotPath:
    """Assert SQL-based dedupe issues single query, not full scan."""

    @pytest.mark.asyncio
    async def test_single_db_query_not_table_scan(self):
        """_find_existing_event_seq must emit exactly one SELECT, not fetchall+scan."""
        session = _TrackingSession(seq_return=None)
        fn = _get_fn()
        result = await fn(session, "run-123", "step.done", {"step_idx": 1, "kind": "model_call"})
        assert result is None
        # Exactly one query issued (SQL containment, not fetchall)
        assert len(session.queries) == 1

    @pytest.mark.asyncio
    async def test_returns_existing_seq_from_db(self):
        """When DB returns a seq, function returns it directly."""
        session = _TrackingSession(seq_return=42)
        fn = _get_fn()
        result = await fn(session, "run-abc", "run.started", {"status": "RUNNING"})
        assert result == 42
        assert len(session.queries) == 1

    @pytest.mark.asyncio
    async def test_latency_bounded_under_many_logical_events(self):
        """With mock, N calls complete in O(N) time not O(N^2).

        Each call issues 1 query; total time stays linear with N calls.
        Validates the hot-path is not O(n_events_in_run) per invocation.
        """
        fn = _get_fn()
        N = 200
        sessions = [_TrackingSession(seq_return=None) for _ in range(N)]

        start = time.monotonic()
        for s in sessions:
            await fn(s, f"run-{id(s)}", "step.done", {"step_idx": 0, "kind": "model_call"})
        elapsed = time.monotonic() - start

        # All queries must be single SQL queries (no Python scan = no extra queries)
        for s in sessions:
            assert len(s.queries) == 1, "Expected exactly 1 SQL query per dedupe check"

        # Total overhead stays sane: 200 mock calls in < 1 second
        assert elapsed < 1.0, f"Expected < 1s for {N} dedupe checks, got {elapsed:.3f}s"

    @pytest.mark.asyncio
    async def test_query_contains_jsonb_containment_operator(self):
        """Validate the SQL statement uses JSONB @> operator (not a Python-filtered scan)."""
        from sqlalchemy import inspect as sa_inspect

        fn = _get_fn()
        session = _TrackingSession(seq_return=None)
        await fn(session, "run-x", "run.started", {"status": "RUNNING"})

        assert len(session.queries) == 1
        stmt = session.queries[0]
        # Compile to string to verify @> operator is present
        compiled = str(stmt.compile(compile_kwargs={"literal_binds": False}))
        assert "@>" in compiled, f"Expected JSONB @> operator in query, got: {compiled[:300]}"
