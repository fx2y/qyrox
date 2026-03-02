"""Unit tests for InfraDurableRunner DBOS wiring semantics."""

from __future__ import annotations

import json

from contracts.agent import RunInput, RunOutput
from contracts.base import ContractMeta
from contracts.codec import pack_contract
from infra.dbos.runtime import InfraDurableRunner


class _Handle:
    async def get_result(self) -> str:
        out = RunOutput(meta=ContractMeta(id="agent", v=1), answer="ok")
        return json.dumps(pack_contract(out))


async def test_submit_uses_async_start_workflow(monkeypatch) -> None:
    calls: list[tuple[str, str, str, bool]] = []
    workflow_ids: list[str] = []

    class _SetWorkflowID:
        def __init__(self, workflow_id: str) -> None:
            self._workflow_id = workflow_id

        def __enter__(self):
            workflow_ids.append(self._workflow_id)
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

    async def _fake_start(func, run_id: str, user_text: str, model_id: str, freeze_mode: bool):
        calls.append((run_id, user_text, model_id, freeze_mode))
        return _Handle()

    def _sync_start(*args, **kwargs):
        raise AssertionError("submit must not call DBOS.start_workflow from async code")

    monkeypatch.setattr("infra.dbos.runtime.SetWorkflowID", _SetWorkflowID)
    monkeypatch.setattr("infra.dbos.runtime.DBOS.start_workflow_async", _fake_start)
    monkeypatch.setattr("infra.dbos.runtime.DBOS.start_workflow", _sync_start)

    runner = InfraDurableRunner(model_id="test")
    inp = RunInput(meta=ContractMeta(id="agent", v=1), run_id="run-1", user_text="hello")
    result = await runner.submit("run-1", inp)

    assert isinstance(result, RunOutput)
    assert workflow_ids == ["run-1"]
    assert calls == [("run-1", "hello", "test", False)]


async def test_replay_uses_async_fork_workflow(monkeypatch) -> None:
    calls: list[tuple[str, int]] = []

    async def _fake_fork(source_run_id: str, from_step: int):
        calls.append((source_run_id, from_step))
        return _Handle()

    def _sync_fork(*args, **kwargs):
        raise AssertionError("replay must not call DBOS.fork_workflow from async code")

    monkeypatch.setattr("infra.dbos.runtime.DBOS.fork_workflow_async", _fake_fork)
    monkeypatch.setattr("infra.dbos.runtime.DBOS.fork_workflow", _sync_fork)

    runner = InfraDurableRunner(model_id="test")
    result = await runner.replay("src-run", 2)

    assert isinstance(result, RunOutput)
    assert calls == [("src-run", 2)]


async def test_fork_uses_source_run_and_requested_new_run_id(monkeypatch) -> None:
    calls: list[tuple[str, int]] = []
    workflow_ids: list[str] = []

    class _SetWorkflowID:
        def __init__(self, workflow_id: str) -> None:
            self._workflow_id = workflow_id

        def __enter__(self):
            workflow_ids.append(self._workflow_id)
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

    async def _fake_fork(source_run_id: str, from_step: int):
        calls.append((source_run_id, from_step))
        return _Handle()

    def _sync_fork(*args, **kwargs):
        raise AssertionError("fork must not call DBOS.fork_workflow from async code")

    monkeypatch.setattr("infra.dbos.runtime.SetWorkflowID", _SetWorkflowID)
    monkeypatch.setattr("infra.dbos.runtime.DBOS.fork_workflow_async", _fake_fork)
    monkeypatch.setattr("infra.dbos.runtime.DBOS.fork_workflow", _sync_fork)

    runner = InfraDurableRunner(model_id="test")
    result = await runner.fork("src-run", 3, "new-run")

    assert isinstance(result, RunOutput)
    assert calls == [("src-run", 3)]
    assert workflow_ids == ["new-run"]
