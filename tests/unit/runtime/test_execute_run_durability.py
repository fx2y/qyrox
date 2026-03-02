"""Unit tests: execute_run must fail closed on persistence errors (C2B).

Fail-closed: any step/event/artifact write Err → abort immediately.
Run status never set to DONE if any persistence step fails.
"""

from __future__ import annotations

from contracts.agent import RunInput, RunOutput
from contracts.api import RunListQuery, RunListView, StepDetailView
from contracts.base import ContractMeta, StoredEnvelope
from contracts.errors import Blame, Err, Kind
from contracts.run import RunSpec, RunStatus, RunView
from contracts.step import StepKind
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

    async def create_run(self, run_id: str, spec: RunSpec) -> None | Err:
        return None

    async def set_run_status(self, run_id: str, status: RunStatus) -> None | Err:
        self.statuses.append(status)
        return None

    async def get_run(self, run_id: str) -> RunView | None | Err:
        return None

    async def list_runs(self, query: RunListQuery) -> RunListView | Err:
        _ = query
        return RunListView(items=())


class _StepStore:
    def __init__(self, *, fail_on: int | None = None) -> None:
        self.steps: list[tuple[int, StepKind]] = []
        self._fail_on = fail_on

    async def next_step_idx(self, run_id: str) -> int | Err:
        return len(self.steps)

    async def append_step(
        self,
        run_id: str,
        step_idx: int,
        kind: StepKind,
        input_env: StoredEnvelope,
        output_env: StoredEnvelope | None,
    ) -> None | Err:
        if self._fail_on is not None and step_idx == self._fail_on:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg="step write failed")
        self.steps.append((step_idx, kind))
        return None

    async def list_steps(self, run_id: str):
        return []

    async def list_step_rows(self, run_id: str):
        return []

    async def get_step_row(self, run_id: str, step_idx: int) -> StepDetailView | None | Err:
        _ = (run_id, step_idx)
        return None


class _EventStore:
    def __init__(self, *, fail: bool = False) -> None:
        self.events: list[object] = []
        self.fail = fail

    async def append_event(self, run_id: str, event: object) -> None | Err:
        if self.fail:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg="event write failed")
        self.events.append(event)
        return None

    async def fetch_events_after(self, run_id: str, after_seq: int):
        return []


class _ArtifactStore:
    def __init__(self, *, fail: bool = False) -> None:
        self.artifacts: list[tuple[str, str, StoredEnvelope]] = []
        self.fail = fail

    async def append_artifact(self, run_id: str, blob_uri: str, meta: StoredEnvelope) -> str | Err:
        if self.fail:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg="artifact write failed")
        self.artifacts.append((run_id, blob_uri, meta))
        return f"art-{len(self.artifacts)}"

    async def get_artifact(self, run_id: str, blob_uri: str):
        for rid, uri, meta in self.artifacts:
            if rid == run_id and uri == blob_uri:
                return meta
        return None

    async def list_artifacts(self, run_id: str):
        return []


async def test_execute_run_persists_steps_and_audit() -> None:
    """Happy path: all steps appended, audit artifact created."""
    run_store = _RunStore()
    step_store = _StepStore()
    event_store = _EventStore()
    artifact_store = _ArtifactStore()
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
        event_store=event_store,
        artifact_store=artifact_store,
    )

    assert isinstance(result, RunOutput)
    assert result.answer == "Paris"
    assert run_store.statuses == [RunStatus.RUNNING, RunStatus.DONE]
    kinds = [k for _, k in step_store.steps]
    assert kinds == [StepKind.NORMALIZE, StepKind.MODEL_CALL, StepKind.TOOL_CALL, StepKind.FINALIZE]
    assert len(artifact_store.artifacts) >= 2  # model audit + tool audit


async def test_execute_run_fails_closed_on_artifact_write_failure() -> None:
    """Artifact write failure -> abort, run never set DONE."""
    run_store = _RunStore()
    step_store = _StepStore()
    event_store = _EventStore()
    artifact_store = _ArtifactStore(fail=True)
    gw = FakeModelGateway([RunOutput(meta=_AGENT_META, answer="Paris")])

    result = await execute_run(
        "run-1",
        _inp(),
        model_gw=gw,
        run_store=run_store,
        step_store=step_store,
        event_store=event_store,
        artifact_store=artifact_store,
    )

    assert isinstance(result, Err)
    assert result.kind == Kind.DB
    assert RunStatus.DONE not in run_store.statuses


async def test_execute_run_fails_closed_on_step_write_failure() -> None:
    """Step write failure -> abort immediately."""
    run_store = _RunStore()
    step_store = _StepStore(fail_on=0)
    event_store = _EventStore()
    artifact_store = _ArtifactStore()
    gw = FakeModelGateway([RunOutput(meta=_AGENT_META, answer="Paris")])

    result = await execute_run(
        "run-1",
        _inp(),
        model_gw=gw,
        run_store=run_store,
        step_store=step_store,
        event_store=event_store,
        artifact_store=artifact_store,
    )

    assert isinstance(result, Err)
    assert result.kind == Kind.DB


async def test_execute_run_tool_call_audited() -> None:
    """Tool call info stored as artifact."""
    run_store = _RunStore()
    step_store = _StepStore()
    event_store = _EventStore()
    artifact_store = _ArtifactStore()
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
        event_store=event_store,
        artifact_store=artifact_store,
    )

    assert isinstance(result, RunOutput)
    assert len(artifact_store.artifacts) == 2
