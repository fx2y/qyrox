"""Base contract primitives: ContractModel + ContractMeta + StoredEnvelope."""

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


class StoredEnvelope(ContractModel):
    """Universal persisted wrapper: every DB payload flows through this shape.

    schema_id + schema_v identify the contract; body is the packed payload dict.
    All repos write StoredEnvelope JSON; codec helpers are the only serializers.
    """

    schema_id: str
    schema_v: int
    body: dict[str, object]
