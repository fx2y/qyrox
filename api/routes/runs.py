"""Run routes: POST /runs, GET /runs/{run_id}. One usecase call per handler."""

import uuid

from fastapi import APIRouter, Depends, HTTPException

from api.deps import (
    get_artifact_store,
    get_event_store,
    get_model_gateway,
    get_run_store,
    get_step_store,
)
from contracts.agent import AGENT_CONTRACT_ID, RUN_INPUT_V, RunInput
from contracts.api import RunCreateBody
from contracts.base import ContractMeta
from contracts.errors import Err, Kind
from contracts.run import RunCreateResponse, RunSpec, RunStatus, RunView
from infra.model.pydantic_ai_gateway import PydanticAIModelGateway
from infra.repos.artifact_repo import ArtifactRepo
from infra.repos.event_repo import EventRepo
from infra.repos.run_repo import RunRepo
from infra.repos.step_repo import StepRepo
from runtime.usecases import get_run as uc_get_run
from runtime.usecases.execute_run import execute_run

router = APIRouter(prefix="/runs", tags=["runs"])

_AGENT_META = ContractMeta(id=AGENT_CONTRACT_ID, v=RUN_INPUT_V)


@router.post("", response_model=RunCreateResponse, status_code=201)
async def post_runs(
    body: RunCreateBody,
    run_store: RunRepo = Depends(get_run_store),
    step_store: StepRepo = Depends(get_step_store),
    event_store: EventRepo = Depends(get_event_store),
    artifact_store: ArtifactRepo = Depends(get_artifact_store),
    model_gw: PydanticAIModelGateway = Depends(get_model_gateway),
) -> RunCreateResponse:
    run_id = body.run_id or str(uuid.uuid4())
    spec = RunSpec(user_text=body.user_text)
    create_err = await run_store.create_run(run_id, spec)
    if isinstance(create_err, Err):
        raise HTTPException(status_code=500, detail=create_err.msg)

    inp = RunInput(meta=_AGENT_META, run_id=run_id, user_text=body.user_text)

    result = await execute_run(
        run_id,
        inp,
        model_gw=model_gw,
        run_store=run_store,
        step_store=step_store,
        event_store=event_store,
        artifact_store=artifact_store,
    )

    if isinstance(result, Err) and result.kind == Kind.DB:
        raise HTTPException(status_code=500, detail=result.msg)

    final_status = RunStatus.DONE if not isinstance(result, Err) else RunStatus.ERR
    return RunCreateResponse(run_id=run_id, status=final_status)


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
