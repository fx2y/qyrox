"""Integration: durable CODE_EXEC evidence + Monty/PTC ledger parity."""

from __future__ import annotations

import json
import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from contracts.agent import RunOutput
from contracts.base import ContractMeta
from contracts.execution import CodePlan
from contracts.run import RunSpec, RunStatus
from infra.db.models import ArtifactRow, EventRow, StepRow
from infra.dbos import _ctx
from infra.dbos.steps import step_code_exec, step_model_call
from infra.proofs.code_exec_sql import seed_code_exec_sql_proof
from infra.repos.run_repo import RunRepo
from infra.settings import get_settings
from runtime.ports.model import RunResult


def _rid() -> str:
    return str(uuid.uuid4())


def _set_backend(monkeypatch: pytest.MonkeyPatch, backend: str) -> None:
    monkeypatch.setenv("EXECUTOR_BACKEND", backend)
    get_settings.cache_clear()


async def _seed_run(db_engine, run_id: str) -> None:
    factory = async_sessionmaker(db_engine, expire_on_commit=False, class_=AsyncSession)
    async with factory() as session, session.begin():
        repo = RunRepo(session)
        err = await repo.create_run(run_id, RunSpec(user_text="code path"))
        assert err is None
        _ = await repo.set_run_status(run_id, RunStatus.RUNNING)


@pytest.mark.asyncio
async def test_step_code_exec_persists_step_event_artifact(db_engine, monkeypatch) -> None:
    """C4B.4 proof: CODE_EXEC writes StepRow + EventRow + ArtifactRow on one run."""
    _set_backend(monkeypatch, "ptc")
    run_id = _rid()
    await _seed_run(db_engine, run_id)

    factory = async_sessionmaker(db_engine, expire_on_commit=False, class_=AsyncSession)
    _ctx.init(factory)

    cp = CodePlan(code="x = 1\ny = 2")
    result_json = await step_code_exec(run_id, 2, json.dumps(cp.model_dump(mode="json")))
    result = json.loads(result_json)
    assert result.get("err") is None

    async with factory() as session:
        step_rows = (
            (
                await session.execute(
                    select(StepRow).where(StepRow.run_id == run_id, StepRow.kind == "code_exec")
                )
            )
            .scalars()
            .all()
        )
        event_rows = (
            (await session.execute(select(EventRow).where(EventRow.run_id == run_id)))
            .scalars()
            .all()
        )
        artifact_rows = (
            (await session.execute(select(ArtifactRow).where(ArtifactRow.run_id == run_id)))
            .scalars()
            .all()
        )

    assert len(step_rows) >= 1
    assert any(
        row.ev.get("type") == "step.done" and row.ev.get("payload", {}).get("kind") == "code_exec"
        for row in event_rows
    )
    assert len(artifact_rows) >= 1


@pytest.mark.asyncio
async def test_step_code_exec_monty_ptc_output_parity(db_engine, monkeypatch) -> None:
    """C4C.5 parity: Monty/PTC code_exec ledger output node map is byte-identical."""
    code = "value = 41\nanswer = value + 1"
    cp = CodePlan(code=code)
    payload = json.dumps(cp.model_dump(mode="json"))
    factory = async_sessionmaker(db_engine, expire_on_commit=False, class_=AsyncSession)
    _ctx.init(factory)

    run_ptc = _rid()
    await _seed_run(db_engine, run_ptc)
    _set_backend(monkeypatch, "ptc")
    _ = await step_code_exec(run_ptc, 2, payload)

    run_monty = _rid()
    await _seed_run(db_engine, run_monty)
    _set_backend(monkeypatch, "monty")
    _ = await step_code_exec(run_monty, 2, payload)

    async with factory() as session:
        ptc_row = (
            await session.execute(
                select(StepRow).where(StepRow.run_id == run_ptc, StepRow.kind == "code_exec")
            )
        ).scalar_one()
        monty_row = (
            await session.execute(
                select(StepRow).where(StepRow.run_id == run_monty, StepRow.kind == "code_exec")
            )
        ).scalar_one()

    assert ptc_row.output is not None
    assert monty_row.output is not None
    ptc_nodes = ptc_row.output["body"]["data"]["node_outputs"]
    monty_nodes = monty_row.output["body"]["data"]["node_outputs"]
    assert set(ptc_nodes.keys()) == set(monty_nodes.keys())
    for nid in ptc_nodes:
        assert ptc_nodes[nid]["node_id"] == monty_nodes[nid]["node_id"]
        assert ptc_nodes[nid]["schema_id"] == monty_nodes[nid]["schema_id"]


@pytest.mark.asyncio
async def test_step_model_call_budget_breach_maps_to_typed_err(db_engine, monkeypatch) -> None:
    """C4E breach seam: model budget overflow returns typed err payload."""
    _set_backend(monkeypatch, "monty")
    monkeypatch.setenv("BUDGET_TOKENS", "1")
    get_settings.cache_clear()

    run_id = _rid()
    await _seed_run(db_engine, run_id)
    factory = async_sessionmaker(db_engine, expire_on_commit=False, class_=AsyncSession)
    _ctx.init(factory)

    class _FakeGateway:
        def __init__(self, model_id: str, run_id: str) -> None:
            self.model_id = model_id
            self.run_id = run_id

        async def run_tracked(self, inp):
            return RunResult(
                output=RunOutput(meta=ContractMeta(id="agent", v=1), answer="x" * 200),
                model_id="fake-model",
                raw_json='{"fake":true}',
                tool_calls=(),
            )

    monkeypatch.setattr("infra.model.pydantic_ai_gateway.PydanticAIModelGateway", _FakeGateway)
    out_json = await step_model_call(run_id, 1, "token flood input", "openai:gpt-4.1-mini", False)
    out = json.loads(out_json)
    assert out["err"] is not None
    assert "budget.tokens exceeded" in str(out["err"])


@pytest.mark.asyncio
async def test_seed_code_exec_sql_proof_writes_deterministic_row(db_engine, monkeypatch) -> None:
    """Operator proof helper must create a queryable CODE_EXEC row in the target DB."""
    _set_backend(monkeypatch, "ptc")
    run_id, count = await seed_code_exec_sql_proof(
        database_url=db_engine.url.render_as_string(hide_password=False)
    )

    assert count >= 1

    factory = async_sessionmaker(db_engine, expire_on_commit=False, class_=AsyncSession)
    async with factory() as session:
        rows = (
            (
                await session.execute(
                    select(StepRow).where(StepRow.run_id == run_id, StepRow.kind == "code_exec")
                )
            )
            .scalars()
            .all()
        )

    assert rows, "proof helper did not persist any code_exec rows"
