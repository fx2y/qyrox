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
from collections.abc import AsyncIterable

from pydantic_ai import messages as _messages
from pydantic_ai.durable_exec.dbos._agent import DBOSAgent
from pydantic_ai.tools import RunContext

from infra.db.models import EventRow
from infra.dbos import _ctx

# Serial tool execution preserves deterministic event ordering for replay.
# Change ONLY after golden suite proves parallel_ordered_events is equivalent.
_PARALLEL_MODE = "sequential"


def _make_event_handler(run_id: str):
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


def build_durable_agent(agent, run_id: str) -> DBOSAgent:
    """Wrap a pydantic_ai Agent with DBOSAgent and live event streaming.

    The wrapped agent emits typed events to the event table during durable execution.
    Use inside @DBOS.workflow bodies only; never call .run_stream() on the result.
    """
    return DBOSAgent(
        agent,
        event_stream_handler=_make_event_handler(run_id),
        parallel_execution_mode=_PARALLEL_MODE,
    )
