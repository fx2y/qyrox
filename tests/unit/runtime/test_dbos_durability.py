"""Unit tests: DBOS durable path - step functions tested in isolation.

Tests exercise step logic without DBOS orchestration (direct async calls).
DB interactions use fake store objects.
"""

from __future__ import annotations

import json

from contracts.agent import RunInput, RunOutput
from contracts.api import ReplayMode, RunListQuery, RunListView
from contracts.base import ContractMeta
from contracts.errors import Blame, Err, Kind
from contracts.run import RunSpec, RunStatus, RunView
from runtime.execution.freeze import call_key
from runtime.execution.plan import build_plan

# ─── call_key determinism ─────────────────────────────────────────────────────


def test_call_key_is_deterministic() -> None:
    """Same kind+args always produce same key."""
    k1 = call_key("model_call", {"user_text": "hello", "model_id": "openai:gpt-4.1-mini"})
    k2 = call_key("model_call", {"user_text": "hello", "model_id": "openai:gpt-4.1-mini"})
    assert k1 == k2
    assert len(k1) == 32  # sha256[:32]


def test_call_key_differs_for_different_inputs() -> None:
    k1 = call_key("model_call", {"user_text": "hello"})
    k2 = call_key("model_call", {"user_text": "world"})
    assert k1 != k2


def test_call_key_differs_for_different_kinds() -> None:
    k1 = call_key("model_call", {"q": "test"})
    k2 = call_key("tool_call", {"q": "test"})
    assert k1 != k2


# ─── pure planner ─────────────────────────────────────────────────────────────


def test_build_plan_returns_plan_ir() -> None:
    """build_plan returns PlanIR with deterministic model node."""
    from contracts.plan_ir import PlanIR

    inp = RunInput(
        meta=ContractMeta(id="agent", v=1),
        run_id="run-test",
        user_text="  hello  ",
    )
    result = build_plan(inp)
    assert isinstance(result, PlanIR)
    assert len(result.nodes) == 1
    assert result.nodes[0].kind == "model"


# ─── durable runner decode ─────────────────────────────────────────────────────


def test_decode_result_run_output() -> None:
    """_decode_result maps run output JSON to RunOutput."""
    from contracts.codec import pack_contract
    from infra.dbos.runtime import _decode_result

    out = RunOutput(meta=ContractMeta(id="agent", v=1), answer="Paris is the capital")
    json_str = json.dumps(pack_contract(out))
    result = _decode_result(json_str)
    assert isinstance(result, RunOutput)
    assert result.answer == "Paris is the capital"


def test_decode_result_err() -> None:
    """_decode_result maps Err JSON to Err."""
    from contracts.codec import pack_contract
    from infra.dbos.runtime import _decode_result

    err = Err(kind=Kind.MODEL, retryable=False, blame=Blame.MODEL, msg="model failed")
    json_str = json.dumps(pack_contract(err))
    result = _decode_result(json_str)
    assert isinstance(result, Err)
    assert result.msg == "model failed"


def test_decode_result_invalid_run_output_shape_returns_db_err() -> None:
    from infra.dbos.runtime import _decode_result

    result = _decode_result(json.dumps({"answer": "missing-meta"}))
    assert isinstance(result, Err)
    assert result.kind == Kind.DB


# ─── submit_run usecase ────────────────────────────────────────────────────────


class _FakeDurableRunner:
    def __init__(self, result: RunOutput | Err) -> None:
        self._result = result
        self.submitted: list[str] = []

    async def submit(self, run_id: str, inp: RunInput) -> RunOutput | Err:
        self.submitted.append(run_id)
        return self._result

    async def replay(self, run_id: str, from_step: int, mode="live") -> RunOutput | Err:
        return self._result

    async def fork(self, source_run_id: str, from_step: int, new_run_id: str) -> RunOutput | Err:
        return self._result


class _FakeRunStore:
    def __init__(self, fail: bool = False) -> None:
        self.created: list[str] = []
        self._fail = fail

    async def create_run(self, run_id: str, spec: RunSpec) -> None | Err:
        if self._fail:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg="db fail")
        self.created.append(run_id)
        return None

    async def set_run_status(self, run_id: str, status: RunStatus) -> None | Err:
        return None

    async def get_run(self, run_id: str) -> RunView | None | Err:
        return None

    async def list_runs(self, query: RunListQuery) -> RunListView | Err:
        _ = query
        return RunListView(items=())


async def test_submit_run_happy_path() -> None:
    """submit_run creates run row then delegates to DurableRunner."""
    from runtime.usecases.submit_run import submit_run

    _meta = ContractMeta(id="agent", v=1)
    inp = RunInput(meta=_meta, run_id="run-x", user_text="question")
    runner = _FakeDurableRunner(RunOutput(meta=_meta, answer="answer"))
    store = _FakeRunStore()

    result = await submit_run("run-x", inp, durable_runner=runner, run_store=store)

    assert isinstance(result, RunOutput)
    assert "run-x" in store.created
    assert "run-x" in runner.submitted


async def test_submit_run_fails_closed_on_db_error() -> None:
    """submit_run returns Err immediately if create_run fails."""
    from runtime.usecases.submit_run import submit_run

    _meta = ContractMeta(id="agent", v=1)
    inp = RunInput(meta=_meta, run_id="run-y", user_text="question")
    runner = _FakeDurableRunner(RunOutput(meta=_meta, answer="answer"))
    store = _FakeRunStore(fail=True)

    result = await submit_run("run-y", inp, durable_runner=runner, run_store=store)

    assert isinstance(result, Err)
    assert result.kind == Kind.DB
    assert "run-y" not in runner.submitted  # never reached workflow


async def test_submit_run_create_false_skips_store() -> None:
    from runtime.usecases.submit_run import submit_run

    _meta = ContractMeta(id="agent", v=1)
    inp = RunInput(meta=_meta, run_id="run-z", user_text="question")
    runner = _FakeDurableRunner(RunOutput(meta=_meta, answer="answer"))

    result = await submit_run("run-z", inp, durable_runner=runner, create=False)

    assert isinstance(result, RunOutput)
    assert runner.submitted == ["run-z"]


# ─── replay/fork usecases ─────────────────────────────────────────────────────


async def test_replay_run_delegates_to_durable_runner() -> None:
    from runtime.usecases.replay_run import replay_run

    _meta = ContractMeta(id="agent", v=1)
    runner = _FakeDurableRunner(RunOutput(meta=_meta, answer="replayed"))
    result = await replay_run("run-1", 2, ReplayMode.LIVE, durable_runner=runner)
    assert isinstance(result, RunOutput)
    assert result.answer == "replayed"


async def test_fork_run_returns_new_run_id() -> None:
    from runtime.usecases.fork_run import fork_run

    _meta = ContractMeta(id="agent", v=1)
    runner = _FakeDurableRunner(RunOutput(meta=_meta, answer="forked"))
    new_id, result = await fork_run("run-src", 1, durable_runner=runner, new_run_id="run-new")
    assert new_id == "run-new"
    assert isinstance(result, RunOutput)


async def test_fork_run_generates_new_id_if_none() -> None:
    from runtime.usecases.fork_run import fork_run

    _meta = ContractMeta(id="agent", v=1)
    runner = _FakeDurableRunner(RunOutput(meta=_meta, answer="forked"))
    new_id, result = await fork_run("run-src", 0, durable_runner=runner)
    assert new_id != "run-src"  # auto-generated UUID
    assert isinstance(result, RunOutput)
