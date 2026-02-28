"""Storage port protocols. Runtime usecases depend on these; infra repos implement them."""

from typing import Protocol

from contracts.api import StepView
from contracts.errors import Err
from contracts.events import EventEnvelope
from contracts.run import RunInputEnvelope, RunStatus, RunView
from contracts.step import BlobMeta, StepState, StepStatus
from contracts.tool_call import ToolCallRecord


class RunStore(Protocol):
    async def create_run(self, envelope: RunInputEnvelope) -> str | Err: ...
    async def set_run_status(self, run_id: str, status: RunStatus) -> None | Err: ...
    async def get_run(self, run_id: str) -> RunView | None | Err: ...


class StepStore(Protocol):
    async def append_step(
        self, run_id: str, idx: int, name: str, state: StepState, status: StepStatus
    ) -> str | Err: ...
    async def next_idx(self, run_id: str) -> int | Err: ...
    async def list_steps(self, run_id: str) -> list[StepView] | Err: ...


class ToolCallStore(Protocol):
    async def append_tool_call(self, record: ToolCallRecord) -> str | Err: ...


class BlobStore(Protocol):
    async def append_blob(self, run_id: str, mime: str, data: bytes) -> BlobMeta | Err: ...


class EventStore(Protocol):
    async def fetch_events_after(
        self, run_id: str, after_seq: int
    ) -> list[EventEnvelope] | Err: ...
