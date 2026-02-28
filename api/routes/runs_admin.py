"""Admin routes: replay, fork, and live-state for operator tooling (C2D).

All routes delegate to typed usecases; DBOS types never leak above infra.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from api.deps import get_durable_runner, get_run_store
from contracts.api import ForkRequest, ReplayRequest
from contracts.errors import Err
from contracts.run import RunCreateResponse, RunStatus, RunView
from infra.repos.run_repo import RunRepo
from runtime.ports.durable import DurableRunner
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
    result = await replay_run(
        run_id, body.from_step_idx, durable_runner=durable_runner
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
    )
    if isinstance(result, Err):
        raise HTTPException(status_code=500, detail=result.msg)
    return RunCreateResponse(run_id=new_id, status=RunStatus.DONE)
