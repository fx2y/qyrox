"""Step routes: GET /runs/{run_id}/steps. One usecase call per handler."""

from fastapi import APIRouter, Depends, HTTPException

from api.deps import get_step_store
from contracts.api import StepListView
from contracts.errors import Err
from infra.repos.step_repo import StepRepo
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
