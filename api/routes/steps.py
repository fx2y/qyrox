"""Step routes: GET /runs/{run_id}/steps, GET /runs/{run_id}/steps/{step_idx}."""

from fastapi import APIRouter, Depends, HTTPException

from api.deps import get_step_store
from contracts.api import StepDetailView, StepListView
from contracts.errors import Err
from infra.repos.step_repo import StepRepo
from runtime.usecases import get_step_detail as uc_get_step_detail
from runtime.usecases import list_steps as uc_list_steps

router = APIRouter(prefix="/runs", tags=["steps"])


@router.get("/{run_id}/steps", response_model=StepListView)
async def list_steps(
    run_id: str,
    store: StepRepo = Depends(get_step_store),
) -> StepListView:
    result = await uc_list_steps.list_steps(store, run_id)
    if isinstance(result, Err):
        raise HTTPException(status_code=500, detail=result.msg)
    return result


@router.get("/{run_id}/steps/{step_idx}", response_model=StepDetailView)
async def get_step_detail(
    run_id: str,
    step_idx: int,
    store: StepRepo = Depends(get_step_store),
) -> StepDetailView:
    result = await uc_get_step_detail.get_step_detail(store, run_id, step_idx)
    if result is None:
        raise HTTPException(status_code=404, detail="step not found")
    if isinstance(result, Err):
        raise HTTPException(status_code=500, detail=result.msg)
    return result
