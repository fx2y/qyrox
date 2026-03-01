"""API transport contracts: request/response shapes for REST endpoints."""

from enum import StrEnum

from contracts.base import ContractModel
from contracts.run import RunStatus
from contracts.step import StepKind


class RunCreateBody(ContractModel):
    """Request body for POST /runs."""

    user_text: str
    run_id: str | None = None  # optional caller-supplied idempotency key (C2C+)


class HealthResponse(ContractModel):
    """Response body for GET /healthz."""

    ok: bool


class RunListItem(ContractModel):
    """Minimal run summary for list responses."""

    run_id: str
    status: RunStatus


class StepView(ContractModel):
    """Step summary for GET /runs/{id}/steps."""

    run_id: str
    step_idx: int
    kind: StepKind


class StepListView(ContractModel):
    """Paginated step list response."""

    run_id: str
    steps: tuple[StepView, ...]


class ReplayMode(StrEnum):
    """Replay mode contract for admin replay endpoint."""

    FREEZE = "freeze"
    LIVE = "live"


class ReplayRequest(ContractModel):
    """Request body for replay/fork operations (C2D+)."""

    run_id: str
    from_step_idx: int = 0  # restart from this step index
    from_node_idx: int | None = None  # optional node-index replay anchor
    mode: ReplayMode = ReplayMode.LIVE


class ForkRequest(ContractModel):
    """Fork a run from step N with a new run_id (C2D+)."""

    source_run_id: str
    from_step_idx: int
    from_node_idx: int | None = None
    new_run_id: str | None = None


class TraceView(ContractModel):
    """JSONL-exportable run trace (C2D+)."""

    run_id: str
    status: RunStatus
    events: tuple[dict[str, object], ...]


class TraceExportResponse(ContractModel):
    """Trace export response with artifact URI."""

    run_id: str
    trace_uri: str
