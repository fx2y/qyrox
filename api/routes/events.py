"""Events route: GET /runs/{run_id}/events — SSE stream of typed EventEnvelopes."""

from fastapi import APIRouter, Depends, HTTPException, Request
from sse_starlette.sse import EventSourceResponse

from api.deps import get_event_store, get_run_store
from contracts.errors import Err
from contracts.events import EventEnvelope
from infra.repos.event_repo import EventRepo
from infra.repos.run_repo import RunRepo
from runtime.usecases.stream_events import gen_events

router = APIRouter(prefix="/runs", tags=["events"])


@router.get(
    "/{run_id}/events",
    response_class=EventSourceResponse,
    responses={
        200: {
            "description": "SSE stream; each data frame is a JSON-encoded EventEnvelope.",
            "content": {
                "text/event-stream": {
                    "schema": EventEnvelope.model_json_schema(),
                }
            },
        }
    },
)
async def stream_run_events(
    run_id: str,
    request: Request,
    event_store: EventRepo = Depends(get_event_store),
    run_store: RunRepo = Depends(get_run_store),
) -> EventSourceResponse:
    """Stream typed events for a run via SSE. Supports Last-Event-ID reconnect (header or query param)."""
    # Validate run exists before opening the stream
    run = await run_store.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")
    if isinstance(run, Err):
        raise HTTPException(status_code=500, detail=run.msg)

    # Header wins; query param last_event_id is the EventSource-compatible alias
    last_event_id = request.headers.get("Last-Event-ID")
    if last_event_id is None:
        last_event_id = request.query_params.get("last_event_id")

    async def _gen():
        async for chunk in gen_events(
            run_id,
            event_store,
            run_store,
            last_event_id=last_event_id,
            is_disconnected=request.is_disconnected,
        ):
            yield chunk

    return EventSourceResponse(_gen())
