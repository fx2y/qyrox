"""Unit tests for InfraDurableRunner DBOS wiring semantics."""

from __future__ import annotations

import json

from contracts.agent import RunOutput
from infra.dbos.runtime import InfraDurableRunner


class _Handle:
    async def get_result(self) -> str:
        return json.dumps({"answer": "ok"})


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

    def _fake_fork(source_run_id: str, from_step: int):
        calls.append((source_run_id, from_step))
        return _Handle()

    monkeypatch.setattr("infra.dbos.runtime.SetWorkflowID", _SetWorkflowID)
    monkeypatch.setattr("infra.dbos.runtime.DBOS.fork_workflow", _fake_fork)

    runner = InfraDurableRunner(model_id="openai:gpt-4.1-mini")
    result = await runner.fork("src-run", 3, "new-run")

    assert isinstance(result, RunOutput)
    assert calls == [("src-run", 3)]
    assert workflow_ids == ["new-run"]
