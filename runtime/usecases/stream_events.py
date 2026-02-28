"""stream_events usecase: DB-poll generator for SSE transport.

gen_events polls fetch_events_after in a tight loop, yields SSE-compatible dicts,
and stops once the run reaches a terminal status with no remaining events.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator

from contracts.codec import pack_contract
from contracts.errors import Err
from contracts.run import RunStatus
from runtime.ports.store import EventStore, RunStore

_POLL_INTERVAL = 0.25
_TERMINAL = {RunStatus.DONE, RunStatus.ERR}


def _parse_last_event_id(header: str | None) -> int:
    """Map Last-Event-ID header to int seq. Returns -1 (before first event) on missing/bad."""
    if not header:
        return -1
    try:
        return int(header)
    except ValueError:
        return -1


async def gen_events(
    run_id: str,
    event_store: EventStore,
    run_store: RunStore,
    *,
    last_event_id: str | None = None,
) -> AsyncIterator[dict[str, str]]:
    """Async generator yielding SSE-format dicts until run terminal or error.

    Yields: {"id": seq_str, "event": type_str, "data": json_str}
    Reconnect: pass Last-Event-ID header value as last_event_id for gapless resume.
    """
    last_seq = _parse_last_event_id(last_event_id)

    while True:
        result = await event_store.fetch_events_after(run_id, last_seq)
        if isinstance(result, Err):
            yield {"event": "err", "data": json.dumps({"msg": result.msg})}
            return

        for evt in result:
            last_seq = evt.seq
            yield {
                "id": str(evt.seq),
                "event": evt.type,
                "data": json.dumps(pack_contract(evt)),
            }

        # Stop streaming once run is terminal and all events are sent
        run = await run_store.get_run(run_id)
        if run is None or isinstance(run, Err):
            yield {"event": "err", "data": json.dumps({"msg": "run not found"})}
            return
        if run.status in _TERMINAL:
            # Drain any remaining events emitted between the last poll and terminal check
            tail = await event_store.fetch_events_after(run_id, last_seq)
            if not isinstance(tail, Err):
                for evt in tail:
                    last_seq = evt.seq
                    yield {
                        "id": str(evt.seq),
                        "event": evt.type,
                        "data": json.dumps(pack_contract(evt)),
                    }
            return

        await asyncio.sleep(_POLL_INTERVAL)
