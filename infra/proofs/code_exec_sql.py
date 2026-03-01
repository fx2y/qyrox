"""Seed a deterministic CODE_EXEC row into the active database for operator SQL proofs."""

from __future__ import annotations

import json
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from contracts.codec import pack_contract
from contracts.execution import CodePlan
from contracts.run import RunSpec, RunStatus
from infra.db.models import StepRow
from infra.dbos import _ctx
from infra.dbos.steps import step_code_exec
from infra.repos.run_repo import RunRepo
from infra.settings import get_settings


def _raise_on_err(err) -> None:
    if err is not None:
        raise RuntimeError(err.msg)


async def seed_code_exec_sql_proof(*, database_url: str | None = None) -> tuple[str, int]:
    """Create one run and one CODE_EXEC step in the target DB, then return (run_id, count)."""
    settings = get_settings()
    db_url = database_url or settings.database_url
    engine = create_async_engine(db_url)
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    _ctx.init(factory)
    run_id = str(uuid.uuid4())

    try:
        async with factory() as session, session.begin():
            repo = RunRepo(session)
            _raise_on_err(await repo.create_run(run_id, RunSpec(user_text="code_exec sql proof")))
            _raise_on_err(await repo.set_run_status(run_id, RunStatus.RUNNING))

        plan = CodePlan(code="value = 40\nanswer = value + 2")
        await step_code_exec(run_id, 2, json.dumps(pack_contract(plan)))

        async with factory() as session, session.begin():
            repo = RunRepo(session)
            _raise_on_err(await repo.set_run_status(run_id, RunStatus.DONE))

        async with factory() as session:
            count = (
                await session.execute(
                    select(func.count())
                    .select_from(StepRow)
                    .where(StepRow.run_id == run_id, StepRow.kind == "code_exec")
                )
            ).scalar_one()
        return run_id, int(count)
    finally:
        await engine.dispose()
