"""Base contract primitives: ContractModel + ContractMeta."""

from pydantic import BaseModel, ConfigDict


class ContractModel(BaseModel):
    """Frozen, strict base for every contract.

    Rules:
    - extra='forbid': unknown fields → ValidationError (no silent passthrough)
    - frozen=True: immutable after construction (safe to cache/hash)
    """

    model_config = ConfigDict(extra="forbid", frozen=True)


class ContractMeta(ContractModel):
    """Identifies a contract family and schema version for persistence."""

    id: str
    v: int
