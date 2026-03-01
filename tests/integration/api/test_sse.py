"""API SSE tests: route transport, resume, and typed error frames (C2B).

EventEnvelope v2: no payload_meta field. RunView.run_id (not id).
"""

from __future__ import annotations

import json
from typing import Any

from httpx import ASGITransport, AsyncClient

from contracts.errors import Blame, Err, Kind
from contracts.events import EventEnvelope
from contracts.run import RunStatus, RunView


class _RunStore:
    def __init__(self, run: RunView | None | Err) -> None:
        self._run = run

    async def get_run(self, run_id: str) -> RunView | None | Err:
        return self._run


class _EventStore:
    def __init__(self, result: list[EventEnvelope] | Err) -> None:
        self._result = result

    async def fetch_events_after(self, run_id: str, after_seq: int) -> list[EventEnvelope] | Err:
        if isinstance(self._result, Err):
            return self._result
        return [event for event in self._result if event.seq > after_seq]


def _done_run() -> RunView:
    return RunView(run_id="run-1", status=RunStatus.DONE)


def _event(seq: int, type_: str) -> EventEnvelope:
    return EventEnvelope(
        seq=seq,
        type=type_,
        ts=1_000_000.0 + seq,
        run_id="run-1",
        payload={"seq": seq},
    )


def _make_app(event_store: _EventStore, run_store: _RunStore):
    from api.deps import get_event_store, get_run_store
    from api.main import create_app

    app = create_app()
    app.dependency_overrides[get_event_store] = lambda: event_store
    app.dependency_overrides[get_run_store] = lambda: run_store
    return app


async def _read_sse(client: AsyncClient, path: str, *, headers: dict[str, str] | None = None):
    frames: list[dict[str, Any]] = []
    async with client.stream("GET", path, headers=headers) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        current: dict[str, str] = {}
        async for raw_line in response.aiter_lines():
            if not raw_line:
                if current:
                    frames.append(
                        {
                            "id": current.get("id"),
                            "event": current.get("event"),
                            "data": json.loads(current.get("data", "{}")),
                        }
                    )
                    current = {}
                continue
            key, _, value = raw_line.partition(":")
            current[key] = value.strip()
        if current:
            frames.append(
                {
                    "id": current.get("id"),
                    "event": current.get("event"),
                    "data": json.loads(current.get("data", "{}")),
                }
            )
    return frames


async def test_sse_route_streams_eventsource_frames_and_resume():
    app = _make_app(
        _EventStore([_event(0, "run.started"), _event(1, "run.done")]),
        _RunStore(_done_run()),
    )

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        frames = await _read_sse(client, "/runs/run-1/events", headers={"Last-Event-ID": "0"})

    assert [frame["id"] for frame in frames] == ["1"]
    assert [frame["event"] for frame in frames] == ["run.done"]
    assert frames[0]["data"]["seq"] == 1
    assert frames[0]["data"]["type"] == "run.done"


async def test_sse_route_returns_typed_stream_error_frame():
    app = _make_app(
        _EventStore(Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg="store down")),
        _RunStore(_done_run()),
    )

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        frames = await _read_sse(client, "/runs/run-1/events")

    assert [frame["event"] for frame in frames] == ["stream.err"]
    err_payload = frames[0]["data"]["payload"]["err"]
    assert err_payload["kind"] == "db"
    assert err_payload["msg"] == "store down"


async def test_sse_route_returns_404_for_missing_run():
    app = _make_app(_EventStore([]), _RunStore(None))

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/runs/run-1/events")

    assert response.status_code == 404


async def test_sse_route_resume_via_query_param():
    """last_event_id query param works as alias for Last-Event-ID header."""
    app = _make_app(
        _EventStore([_event(0, "run.started"), _event(1, "run.done")]),
        _RunStore(_done_run()),
    )

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        frames = await _read_sse(client, "/runs/run-1/events?last_event_id=0")

    assert [frame["id"] for frame in frames] == ["1"]
    assert frames[0]["event"] == "run.done"
