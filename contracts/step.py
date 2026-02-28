"""Step and blob contracts: ledger row shapes with typed state envelopes."""

from enum import StrEnum

from contracts.base import ContractMeta, ContractModel
from contracts.errors import Err

STEP_CONTRACT_ID = "step"
BLOB_CONTRACT_ID = "blob"


class StepStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    DONE = "DONE"
    ERR = "ERR"


class StepState(ContractModel):
    """Typed payload for a step row; wraps state_json in the ledger."""

    meta: ContractMeta
    data: dict[str, object]
    err: Err | None = None


class BlobMeta(ContractModel):
    """Reference to an immutable binary artifact stored in the blob table."""

    id: str
    run_id: str
    mime: str
    sha256: str
    size_bytes: int
