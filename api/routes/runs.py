"""Run routes: POST /runs, GET /runs, GET /runs/{run_id}. One usecase call per handler."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from api.deps import (
    ensure_live_model_ready,
    get_durable_runner,
    get_run_store,
)
from contracts.agent import AGENT_CONTRACT_ID, RUN_INPUT_V, RunInput
from contracts.api import RunCreateBody, RunListQuery, RunListView
from contracts.base import ContractMeta
from contracts.errors import Err, Kind
from contracts.run import RunCreateResponse, RunSpec, RunStatus, RunView
from infra.repos.run_repo import RunRepo
from runtime.ports.durable import DurableRunner
from runtime.usecases import get_run as uc_get_run
from runtime.usecases import list_runs as uc_list_runs
from runtime.usecases import submit_run as uc_submit_run

router = APIRouter(prefix="/runs", tags=["runs"])

_AGENT_META = ContractMeta(id=AGENT_CONTRACT_ID, v=RUN_INPUT_V)


@router.get("", response_model=RunListView)
async def list_runs(
    status: list[RunStatus] = Query(default=[]),
    q: str | None = None,
    cursor: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    store: RunRepo = Depends(get_run_store),
) -> RunListView:
    """Paginated run list; supports status/text filter and keyset cursor."""
    query = RunListQuery(status=tuple(status), q=q, cursor=cursor, limit=limit)
    result = await uc_list_runs.list_runs(store, query)
    if isinstance(result, Err):
        raise HTTPException(status_code=500, detail=result.msg)
    return result


@router.post("", response_model=RunCreateResponse, status_code=201)
async def post_runs(
    body: RunCreateBody,
    request: Request,
    durable_runner: DurableRunner = Depends(get_durable_runner),
) -> RunCreateResponse:
    ensure_live_model_ready()
    run_id = body.run_id or str(uuid.uuid4())
    spec = RunSpec(user_text=body.user_text)

    # Phase 1: Create run row in a committed transaction so the workflow step can see it.
    async with request.app.state.session_factory() as session, session.begin():
        repo = RunRepo(session)
        create_err = await repo.create_run(run_id, spec)
        if isinstance(create_err, Err):
            raise HTTPException(status_code=500, detail=create_err.msg)

    # Phase 2: Run durable workflow through runtime usecase.
    inp = RunInput(meta=_AGENT_META, run_id=run_id, user_text=body.user_text)
    result = await uc_submit_run.submit_run(
        run_id,
        inp,
        durable_runner=durable_runner,
        create=False,
    )

    final_status = RunStatus.DONE if not isinstance(result, Err) else RunStatus.ERR
    if isinstance(result, Err) and result.kind == Kind.DB:
        raise HTTPException(status_code=500, detail=result.msg)

    # Phase 3: Ensure final status persisted (idempotent; workflow may have set it already).
    async with request.app.state.session_factory() as session, session.begin():
        repo = RunRepo(session)
        status_err = await repo.set_run_status(run_id, final_status)
        if isinstance(status_err, Err):
            raise HTTPException(status_code=500, detail=status_err.msg)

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
