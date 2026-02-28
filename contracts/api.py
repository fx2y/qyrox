"""API transport contracts: request/response shapes for REST endpoints."""

from contracts.base import ContractModel
from contracts.run import RunStatus
from contracts.step import StepStatus


class RunCreateBody(ContractModel):
    """Request body for POST /runs."""

    user_text: str


class HealthResponse(ContractModel):
    """Response body for GET /healthz."""

    ok: bool


class RunListItem(ContractModel):
    """Minimal run summary for list responses."""

    id: str
    status: RunStatus


class StepView(ContractModel):
    """Step summary for GET /runs/{id}/steps."""

    id: str
    run_id: str
    idx: int
    name: str
    status: StepStatus


class StepListView(ContractModel):
    """Paginated step list response."""

    run_id: str
    steps: tuple[StepView, ...]
