"""Storage port protocols for C2. Runtime usecases depend on these; infra repos implement them."""

from typing import Protocol

from contracts.api import RunListQuery, RunListView, StepDetailView, StepView
from contracts.base import StoredEnvelope
from contracts.errors import Err
from contracts.events import EventEnvelope
from contracts.run import RunSpec, RunStatus, RunView
from contracts.step import StepKind


class RunStore(Protocol):
    async def create_run(self, run_id: str, spec: RunSpec) -> None | Err: ...
    async def set_run_status(self, run_id: str, status: RunStatus) -> None | Err: ...
    async def get_run(self, run_id: str) -> RunView | None | Err: ...
    async def list_runs(self, query: RunListQuery) -> RunListView | Err: ...


class StepStore(Protocol):
    async def append_step(
        self,
        run_id: str,
        step_idx: int,
        kind: StepKind,
        input_env: StoredEnvelope,
        output_env: StoredEnvelope | None,
    ) -> None | Err: ...
    async def next_step_idx(self, run_id: str) -> int | Err: ...
    async def list_steps(self, run_id: str) -> list[StepView] | Err: ...
    async def list_step_rows(self, run_id: str) -> list[dict[str, object]] | Err: ...
    async def get_step_row(self, run_id: str, step_idx: int) -> StepDetailView | None | Err: ...


class EventStore(Protocol):
    async def append_event(self, run_id: str, event: EventEnvelope) -> None | Err: ...
    async def fetch_events_after(
        self, run_id: str, after_seq: int
    ) -> list[EventEnvelope] | Err: ...


class IoFreezeStore(Protocol):
    async def get_freeze(
        self, run_id: str, step_idx: int, call_key: str
    ) -> StoredEnvelope | None | Err: ...
    async def put_freeze(
        self, run_id: str, step_idx: int, call_key: str, output: StoredEnvelope
    ) -> None | Err: ...


class ArtifactStore(Protocol):
    async def append_artifact(
        self, run_id: str, blob_uri: str, meta: StoredEnvelope
    ) -> str | Err: ...
    async def get_artifact(self, run_id: str, blob_uri: str) -> object | None | Err: ...
    async def list_artifacts(self, run_id: str) -> list[dict[str, object]] | Err: ...
