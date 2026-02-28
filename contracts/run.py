"""Run lifecycle contracts: status, spec (input), view, and create-response."""

from enum import StrEnum

from contracts.base import ContractModel

RUN_SPEC_ID = "run.spec"
RUN_SPEC_V = 1


class RunStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    DONE = "DONE"
    ERR = "ERR"


DONE_STATUSES = frozenset({RunStatus.DONE, RunStatus.ERR})


class RunSpec(ContractModel):
    """Canonical input stored in the run row (input jsonb column)."""

    user_text: str


class RunView(ContractModel):
    """Read-only run summary returned by GET /runs/{id}."""

    run_id: str
    status: RunStatus


class RunCreateResponse(ContractModel):
    """Response from POST /runs."""

    run_id: str
    status: RunStatus
