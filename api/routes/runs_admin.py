"""Admin routes: replay, fork, and live-state for operator tooling (C2D).

All routes delegate to typed usecases; DBOS types never leak above infra.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

from api.deps import (
    ensure_live_model_ready,
    get_artifact_store,
    get_event_store,
    get_run_store,
    get_step_store,
    resolve_durable_runner,
)
from contracts.api import ForkRequest, ReplayMode, ReplayRequest, TraceExportResponse, TraceView
from contracts.errors import Err
from contracts.run import RunCreateResponse, RunStatus, RunView
from infra.repos.artifact_repo import ArtifactRepo
from infra.repos.event_repo import EventRepo
from infra.repos.run_repo import RunRepo
from infra.repos.step_repo import StepRepo
from runtime.tracing.export import export_run_trace
from runtime.usecases.fork_run import fork_run
from runtime.usecases.get_run import get_run
from runtime.usecases.get_trace_content import get_trace_content
from runtime.usecases.replay_run import replay_run

router = APIRouter(prefix="/admin/runs", tags=["admin"])


@router.get("/{run_id}", response_model=RunView)
async def admin_get_run(
    run_id: str,
    store: RunRepo = Depends(get_run_store),
) -> RunView:
    result = await get_run(store, run_id)
    if result is None:
        raise HTTPException(status_code=404, detail="run not found")
    if isinstance(result, Err):
        raise HTTPException(status_code=500, detail=result.msg)
    return result


@router.post("/{run_id}/replay", response_model=RunCreateResponse, status_code=202)
async def admin_replay_run(
    run_id: str,
    body: ReplayRequest,
    request: Request,
) -> RunCreateResponse:
    if body.run_id != run_id:
        raise HTTPException(
            status_code=422,
            detail=f"path run_id ({run_id}) must match body.run_id ({body.run_id})",
        )
    if body.mode == ReplayMode.LIVE:
        ensure_live_model_ready()
    durable_runner = resolve_durable_runner(request)
    result = await replay_run(
        run_id,
        body.from_step_idx,
        body.mode,
        durable_runner=durable_runner,
        from_node=body.from_node_idx,
    )
    if isinstance(result, Err):
        raise HTTPException(status_code=500, detail=result.msg)
    return RunCreateResponse(run_id=run_id, status=RunStatus.DONE)


@router.post("/fork", response_model=RunCreateResponse, status_code=202)
async def admin_fork_run(
    body: ForkRequest,
    request: Request,
) -> RunCreateResponse:
    durable_runner = resolve_durable_runner(request)
    new_id, result = await fork_run(
        body.source_run_id,
        body.from_step_idx,
        durable_runner=durable_runner,
        new_run_id=body.new_run_id,
        from_node=body.from_node_idx,
    )
    if isinstance(result, Err):
        raise HTTPException(status_code=500, detail=result.msg)
    return RunCreateResponse(run_id=new_id, status=RunStatus.DONE)


@router.post("/{run_id}/trace", response_model=TraceExportResponse, status_code=200)
async def admin_export_trace(
    run_id: str,
    event_store: EventRepo = Depends(get_event_store),
    step_store: StepRepo = Depends(get_step_store),
    artifact_store: ArtifactRepo = Depends(get_artifact_store),
) -> TraceExportResponse:
    uri = await export_run_trace(
        run_id,
        event_store=event_store,
        step_store=step_store,
        artifact_store=artifact_store,
    )
    if isinstance(uri, Err):
        raise HTTPException(status_code=500, detail=uri.msg)
    return TraceExportResponse(run_id=run_id, trace_uri=uri)


@router.get("/{run_id}/trace/content", response_model=TraceView)
async def admin_get_trace_content(
    run_id: str,
    run_store: RunRepo = Depends(get_run_store),
    event_store: EventRepo = Depends(get_event_store),
    step_store: StepRepo = Depends(get_step_store),
) -> TraceView:
    """Return inline trace JSON (events + status) without local file access."""
    result = await get_trace_content(
        run_id,
        run_store=run_store,
        event_store=event_store,
        step_store=step_store,
    )
    if result is None:
        raise HTTPException(status_code=404, detail="run not found")
    if isinstance(result, Err):
        raise HTTPException(status_code=500, detail=result.msg)
    return result
