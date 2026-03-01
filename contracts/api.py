"""API transport contracts: request/response shapes for REST endpoints."""

from datetime import datetime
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
    """Run summary for list responses; additive fields optional for backward compat."""

    run_id: str
    status: RunStatus
    created_at: datetime | None = None
    duration_ms: int | None = None  # wall-clock ms from first to last step
    last_step_kind: StepKind | None = None
    last_step_idx: int | None = None


class RunListQuery(ContractModel):
    """Filter + cursor params for GET /runs list."""

    status: tuple[RunStatus, ...] = ()
    q: str | None = None  # text search on run_id
    cursor: str | None = None  # opaque keyset cursor (base64 encoded)
    limit: int = 50


class RunListView(ContractModel):
    """Paginated run list response."""

    items: tuple[RunListItem, ...]
    next_cursor: str | None = None


class StepView(ContractModel):
    """Step summary for GET /runs/{id}/steps."""

    run_id: str
    step_idx: int
    kind: StepKind


class StepDetailView(ContractModel):
    """Full step detail for GET /runs/{id}/steps/{idx}: timing + envelopes."""

    run_id: str
    step_idx: int
    kind: StepKind
    started_at: datetime | None = None
    ended_at: datetime | None = None
    duration_ms: int | None = None
    input: dict[str, object] | None = None   # StoredEnvelope body
    output: dict[str, object] | None = None  # StoredEnvelope body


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
