"""Admin routes: replay, fork, and live-state for operator tooling (C2D).

All routes delegate to typed usecases; DBOS types never leak above infra.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from api.deps import (
    get_artifact_store,
    get_durable_runner,
    get_event_store,
    get_run_store,
    get_step_store,
)
from contracts.api import ForkRequest, ReplayRequest, TraceExportResponse
from contracts.errors import Err
from contracts.run import RunCreateResponse, RunStatus, RunView
from infra.repos.artifact_repo import ArtifactRepo
from infra.repos.event_repo import EventRepo
from infra.repos.run_repo import RunRepo
from infra.repos.step_repo import StepRepo
from runtime.ports.durable import DurableRunner
from runtime.tracing.export import export_run_trace
from runtime.usecases.fork_run import fork_run
from runtime.usecases.get_run import get_run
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
    durable_runner: DurableRunner = Depends(get_durable_runner),
) -> RunCreateResponse:
    if body.run_id != run_id:
        raise HTTPException(
            status_code=422,
            detail=f"path run_id ({run_id}) must match body.run_id ({body.run_id})",
        )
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
    durable_runner: DurableRunner = Depends(get_durable_runner),
) -> RunCreateResponse:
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
