"""Unit tests: execute_run must fail closed on persistence errors."""

from __future__ import annotations

import json

from contracts.agent import RunInput, RunOutput
from contracts.base import ContractMeta
from contracts.errors import Blame, Err, Kind
from contracts.run import RunStatus
from contracts.step import BlobMeta, StepState, StepStatus
from contracts.tool_call import ToolCallRecord
from contracts.tool_lookup import LOOKUP_IN_META, LOOKUP_OUT_META
from runtime.ports.model import ToolCallInfo
from runtime.usecases.execute_run import execute_run
from tests.fakes.fake_model_gateway import FakeModelGateway

_AGENT_META = ContractMeta(id="agent", v=1)


def _inp(run_id: str = "run-1") -> RunInput:
    return RunInput(meta=_AGENT_META, run_id=run_id, user_text="question")


class _RunStore:
    def __init__(self) -> None:
        self.statuses: list[RunStatus] = []

    async def create_run(self, envelope) -> str | Err:
        return "run-1"

    async def set_run_status(self, run_id: str, status: RunStatus) -> None | Err:
        self.statuses.append(status)
        return None

    async def get_run(self, run_id: str):
        return None


class _StepStore:
    def __init__(self) -> None:
        self.steps: list[tuple[int, str, StepStatus, StepState]] = []

    async def next_idx(self, run_id: str) -> int | Err:
        return len(self.steps)

    async def append_step(
        self, run_id: str, idx: int, name: str, state: StepState, status: StepStatus
    ) -> str | Err:
        self.steps.append((idx, name, status, state))
        return f"step-{idx}"

    async def list_steps(self, run_id: str):
        return []


class _BlobStore:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.calls: list[tuple[str, str, bytes]] = []

    async def append_blob(self, run_id: str, mime: str, data: bytes) -> BlobMeta | Err:
        if self.fail:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg="blob write failed")
        self.calls.append((run_id, mime, data))
        return BlobMeta(
            id="blob-1",
            run_id=run_id,
            mime=mime,
            sha256="sha",
            size_bytes=len(data),
        )


class _ToolStore:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.records: list[ToolCallRecord] = []

    async def append_tool_call(self, record: ToolCallRecord) -> str | Err:
        if self.fail:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg="tool write failed")
        self.records.append(record)
        return record.id


async def test_execute_run_persists_raw_json_and_typed_tool_payloads() -> None:
    run_store = _RunStore()
    step_store = _StepStore()
    blob_store = _BlobStore()
    tool_store = _ToolStore()
    tool_call = ToolCallInfo(
        tool_id="lookup",
        in_meta=LOOKUP_IN_META,
        in_payload={"q": "france"},
        out_meta=LOOKUP_OUT_META,
        out_payload={"hits": ["Paris"]},
    )
    gw = FakeModelGateway(
        [RunOutput(meta=_AGENT_META, answer="Paris")],
        tool_calls=[[tool_call]],
        raw_json=['{"messages":["tool+answer"]}'],
        model_id="fake-model",
    )

    result = await execute_run(
        "run-1",
        _inp(),
        model_gw=gw,
        run_store=run_store,
        step_store=step_store,
        tool_store=tool_store,
        blob_store=blob_store,
    )

    assert isinstance(result, RunOutput)
    assert run_store.statuses == [RunStatus.RUNNING, RunStatus.DONE]
    assert [name for _, name, _, _ in step_store.steps] == [
        "normalize_input",
        "model_call",
        "tool_call",
        "finalize_output",
    ]
    blob_payload = json.loads(blob_store.calls[0][2].decode())
    assert blob_payload["raw_json"] == '{"messages":["tool+answer"]}'
    assert blob_payload["model_id"] == "fake-model"
    assert tool_store.records[0].in_payload == {"q": "france"}
    assert tool_store.records[0].out_payload == {"hits": ["Paris"]}


async def test_execute_run_returns_db_err_when_blob_write_fails() -> None:
    run_store = _RunStore()
    step_store = _StepStore()
    blob_store = _BlobStore(fail=True)
    tool_store = _ToolStore()
    gw = FakeModelGateway([RunOutput(meta=_AGENT_META, answer="Paris")])

    result = await execute_run(
        "run-1",
        _inp(),
        model_gw=gw,
        run_store=run_store,
        step_store=step_store,
        tool_store=tool_store,
        blob_store=blob_store,
    )

    assert isinstance(result, Err)
    assert result.kind == Kind.DB
    assert run_store.statuses == [RunStatus.RUNNING]
    assert [name for _, name, _, _ in step_store.steps] == ["normalize_input", "model_call"]


async def test_execute_run_returns_db_err_when_tool_write_fails() -> None:
    run_store = _RunStore()
    step_store = _StepStore()
    blob_store = _BlobStore()
    tool_store = _ToolStore(fail=True)
    tool_call = ToolCallInfo(
        tool_id="lookup",
        in_meta=LOOKUP_IN_META,
        in_payload={"q": "france"},
        out_meta=LOOKUP_OUT_META,
        out_payload={"hits": ["Paris"]},
    )
    gw = FakeModelGateway(
        [RunOutput(meta=_AGENT_META, answer="Paris")],
        tool_calls=[[tool_call]],
    )

    result = await execute_run(
        "run-1",
        _inp(),
        model_gw=gw,
        run_store=run_store,
        step_store=step_store,
        tool_store=tool_store,
        blob_store=blob_store,
    )

    assert isinstance(result, Err)
    assert result.kind == Kind.DB
    assert run_store.statuses == [RunStatus.RUNNING]
    assert [name for _, name, _, _ in step_store.steps] == [
        "normalize_input",
        "model_call",
        "tool_call",
    ]
