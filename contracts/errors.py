"""Error envelope: cross-boundary error representation without exceptions."""

from enum import StrEnum

from contracts.base import ContractModel


class Kind(StrEnum):
    VALIDATION = "validation"
    TOOL = "tool"
    MODEL = "model"
    DB = "db"
    UNKNOWN = "unknown"


class Blame(StrEnum):
    USER = "user"
    MODEL = "model"
    TOOL = "tool"
    SYS = "sys"


class Err(ContractModel):
    """Boundary-safe error. Never raise across module seams; convert to Err."""

    kind: Kind
    retryable: bool
    blame: Blame
    msg: str
    data: dict[str, object] | None = None
