"""Run lifecycle contracts: status, input envelope, view, and create-response."""

from enum import StrEnum

from contracts.base import ContractMeta, ContractModel

RUN_CONTRACT_ID = "run"
RUN_INPUT_CONTRACT_ID = "run.input"


class RunStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    DONE = "DONE"
    ERR = "ERR"


class RunInputEnvelope(ContractModel):
    """Persisted wrapper around arbitrary run input; carries version metadata."""

    meta: ContractMeta
    user_text: str


class RunView(ContractModel):
    """Read-only summary of a run row (returned by GET /runs/{id})."""

    id: str
    status: RunStatus
    input_contract_id: str
    input_v: int


class RunCreateResponse(ContractModel):
    """Response from POST /runs."""

    id: str
    status: RunStatus
