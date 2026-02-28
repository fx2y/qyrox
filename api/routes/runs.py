"""Run routes: POST /runs, GET /runs/{run_id}. One usecase call per handler."""

from fastapi import APIRouter, Depends, HTTPException

from api.deps import (
    get_blob_store,
    get_model_gateway,
    get_run_store,
    get_step_store,
    get_tool_store,
)
from contracts.agent import RunInput
from contracts.api import RunCreateBody
from contracts.base import ContractMeta
from contracts.errors import Err, Kind
from contracts.run import RunCreateResponse, RunInputEnvelope, RunStatus, RunView
from infra.model.pydantic_ai_gateway import PydanticAIModelGateway
from infra.repos.blob_repo import BlobRepo
from infra.repos.run_repo import RunRepo
from infra.repos.step_repo import StepRepo
from infra.repos.tool_repo import ToolCallRepo
from runtime.usecases import create_run as uc_create_run
from runtime.usecases import get_run as uc_get_run
from runtime.usecases.execute_run import execute_run

router = APIRouter(prefix="/runs", tags=["runs"])

_INPUT_META = ContractMeta(id="run.input", v=1)
_AGENT_META = ContractMeta(id="agent", v=1)


@router.post("", response_model=RunCreateResponse, status_code=201)
async def post_runs(
    body: RunCreateBody,
    run_store: RunRepo = Depends(get_run_store),
    step_store: StepRepo = Depends(get_step_store),
    tool_store: ToolCallRepo = Depends(get_tool_store),
    blob_store: BlobRepo = Depends(get_blob_store),
    model_gw: PydanticAIModelGateway = Depends(get_model_gateway),
) -> RunCreateResponse:
    envelope = RunInputEnvelope(meta=_INPUT_META, user_text=body.user_text)
    create_result = await uc_create_run.create_run(run_store, envelope)
    if isinstance(create_result, Err):
        raise HTTPException(status_code=500, detail=create_result.msg)

    run_id = create_result.id
    inp = RunInput(meta=_AGENT_META, run_id=run_id, user_text=body.user_text)

    # Execute synchronously (C1 - no queue/background yet)
    result = await execute_run(
        run_id,
        inp,
        model_gw=model_gw,
        run_store=run_store,
        step_store=step_store,
        tool_store=tool_store,
        blob_store=blob_store,
    )

    if isinstance(result, Err) and result.kind == Kind.DB:
        raise HTTPException(status_code=500, detail=result.msg)

    final_status = RunStatus.DONE if not isinstance(result, Err) else RunStatus.ERR
    return RunCreateResponse(id=run_id, status=final_status)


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
