"""DBOSAgent wrapper with event_stream_handler for live event emission (C2D.2).

Wraps a pydantic_ai Agent with DBOSAgent so model/tool calls become DBOS steps
and events are emitted to the event table via _ctx during workflow execution.

PARALLEL POLICY (C2E.3):
  Default mode is SERIAL ("sequential"). Parallel tool execution is NOT enabled
  unless there is an explicit, tested proof that ordered emission holds.
  Rationale: deterministic replay requires a stable event sequence. Out-of-order
  tool side effects break checkpoint→resume equivalence.

Anti-pattern: do NOT call agent.run_stream() inside a DBOS workflow.
Use DBOSAgent.run() with sequential or parallel_ordered_events mode only.
"""

from __future__ import annotations

import time
from collections.abc import AsyncIterable, Callable
from threading import Lock

from pydantic_ai import messages as _messages
from pydantic_ai.durable_exec.dbos._agent import DBOSAgent
from pydantic_ai.tools import RunContext

from infra.db.models import EventRow
from infra.dbos import _ctx

# Serial tool execution preserves deterministic event ordering for replay.
# Change ONLY after golden suite proves parallel_ordered_events is equivalent.
_PARALLEL_MODE = "sequential"
RunIdResolver = Callable[[], str | None]
_DURABLE_AGENT_CACHE: dict[str, DBOSAgent] = {}
_DURABLE_AGENT_LOCK = Lock()


def _resolve_run_id(run_id_resolver: RunIdResolver) -> str:
    run_id = run_id_resolver()
    return run_id if run_id else "run-unknown"


def _make_event_handler(run_id_resolver: RunIdResolver):
    """Return an EventStreamHandler that appends pydantic_ai stream events to the event table."""

    async def handler(
        ctx: RunContext,  # type: ignore[type-arg]
        stream: AsyncIterable[_messages.AgentStreamEvent],
    ) -> None:
        """Append each AgentStreamEvent as an EventEnvelope row."""
        from sqlalchemy import func, select
        from sqlalchemy.dialects.postgresql import insert as pg_insert

        from contracts.codec import pack_contract
        from contracts.events import EventEnvelope

        async for ev in stream:
            run_id = _resolve_run_id(run_id_resolver)
            ev_type = type(ev).__name__
            payload: dict = {}
            try:
                payload = {"type": ev_type, "detail": str(ev)}
            except Exception:
                payload = {"raw": str(ev)}

            async with _ctx.session_ctx() as s:
                result = await s.execute(
                    select(func.max(EventRow.seq)).where(EventRow.run_id == run_id)
                )
                seq = (result.scalar_one_or_none() or -1) + 1
                envelope = EventEnvelope(
                    seq=seq,
                    type=f"agent.{ev_type}",
                    ts=time.time(),
                    run_id=run_id,
                    payload=payload,
                )
                stmt = (
                    pg_insert(EventRow)
                    .values(run_id=run_id, seq=seq, ev=pack_contract(envelope))
                    .on_conflict_do_nothing()
                )
                await s.execute(stmt)

    return handler


def _build_cached_agent(agent, *, name: str, run_id_resolver: RunIdResolver) -> DBOSAgent:
    """Create a new DBOSAgent wrapper for a given cache key."""
    return DBOSAgent(
        agent,
        name=name,
        event_stream_handler=_make_event_handler(run_id_resolver),
        parallel_execution_mode=_PARALLEL_MODE,
    )


def build_durable_agent(agent, *, name: str, run_id_resolver: RunIdResolver) -> DBOSAgent:
    """Return a singleton DBOSAgent wrapper keyed by name.

    Re-registering the same DBOSAgent name raises duplicate-instance errors in DBOS.
    Cache the wrapper so run/replay/fork paths reuse one registration per model profile.
    """
    cached = _DURABLE_AGENT_CACHE.get(name)
    if cached is not None:
        return cached

    with _DURABLE_AGENT_LOCK:
        cached = _DURABLE_AGENT_CACHE.get(name)
        if cached is not None:
            return cached
        durable = _build_cached_agent(agent, name=name, run_id_resolver=run_id_resolver)
        _DURABLE_AGENT_CACHE[name] = durable
        return durable


def _clear_durable_agent_cache() -> None:
    """Test helper: clear cached DBOSAgent wrappers."""
    with _DURABLE_AGENT_LOCK:
        _DURABLE_AGENT_CACHE.clear()
