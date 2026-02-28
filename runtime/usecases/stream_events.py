"""stream_events usecase: DB-poll generator for SSE transport.

gen_events polls fetch_events_after in a tight loop, yields SSE-compatible dicts,
and stops once the run reaches a terminal status with no remaining events.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from time import time

from contracts.base import ContractMeta
from contracts.codec import pack_contract
from contracts.errors import Blame, Err, Kind
from contracts.events import EventEnvelope
from contracts.run import RunStatus
from runtime.ports.store import EventStore, RunStore

_POLL_INTERVAL = 0.25
_TERMINAL = {RunStatus.DONE, RunStatus.ERR}
_STREAM_ERR_META = ContractMeta(id="stream.err", v=1)


def _parse_last_event_id(header: str | None) -> int:
    """Map Last-Event-ID header to int seq. Returns -1 (before first event) on missing/bad."""
    if not header:
        return -1
    try:
        return int(header)
    except ValueError:
        return -1


def _sse_frame(evt: EventEnvelope) -> dict[str, str]:
    return {
        "id": str(evt.seq),
        "event": evt.type,
        "data": json.dumps(pack_contract(evt)),
    }


def _stream_err_event(run_id: str, seq: int, err: Err) -> EventEnvelope:
    return EventEnvelope(
        seq=seq,
        type="stream.err",
        ts=time(),
        run_id=run_id,
        payload_meta=_STREAM_ERR_META,
        payload={"err": pack_contract(err)},
    )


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
            last_seq += 1
            yield _sse_frame(_stream_err_event(run_id, last_seq, result))
            return

        for evt in result:
            last_seq = evt.seq
            yield _sse_frame(evt)

        # Stop streaming once run is terminal and all events are sent
        run = await run_store.get_run(run_id)
        if isinstance(run, Err):
            last_seq += 1
            yield _sse_frame(_stream_err_event(run_id, last_seq, run))
            return
        if run is None:
            last_seq += 1
            yield _sse_frame(
                _stream_err_event(
                    run_id,
                    last_seq,
                    Err(
                        kind=Kind.DB,
                        retryable=False,
                        blame=Blame.SYS,
                        msg="run not found",
                    ),
                )
            )
            return
        if run.status in _TERMINAL:
            # Drain any remaining events emitted between the last poll and terminal check
            tail = await event_store.fetch_events_after(run_id, last_seq)
            if isinstance(tail, Err):
                last_seq += 1
                yield _sse_frame(_stream_err_event(run_id, last_seq, tail))
                return
            for evt in tail:
                last_seq = evt.seq
                yield _sse_frame(evt)
            return

        await asyncio.sleep(_POLL_INTERVAL)
