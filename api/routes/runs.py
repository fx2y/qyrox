"""Run routes: POST /runs, GET /runs/{run_id}. One usecase call per handler."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api.deps import get_run_store
from contracts.base import ContractMeta
from contracts.errors import Err
from contracts.run import RunCreateResponse, RunInputEnvelope, RunView
from infra.repos.run_repo import RunRepo
from runtime.usecases import create_run as uc_create_run
from runtime.usecases import get_run as uc_get_run

router = APIRouter(prefix="/runs", tags=["runs"])

_INPUT_META = ContractMeta(id="run.input", v=1)


class RunCreateBody(BaseModel):
    user_text: str


@router.post("", response_model=RunCreateResponse, status_code=201)
async def post_runs(
    body: RunCreateBody,
    store: RunRepo = Depends(get_run_store),
) -> RunCreateResponse:
    envelope = RunInputEnvelope(meta=_INPUT_META, user_text=body.user_text)
    result = await uc_create_run.create_run(store, envelope)
    if isinstance(result, Err):
        raise HTTPException(status_code=500, detail=result.msg)
    return result


@router.get("/{run_id}", response_model=RunView)
async def get_run(
    run_id: str,
    store: RunRepo = Depends(get_run_store),
) -> RunView:
    result = await uc_get_run.get_run(store, run_id)
    if result is None:
        raise HTTPException(status_code=404, detail="run not found")
    if isinstance(result, Err):
        raise HTTPException(status_code=500, detail=result.msg)
    return result
