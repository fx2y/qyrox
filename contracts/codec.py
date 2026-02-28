"""Boundary codecs: single point of raw→contract conversion.

Rules:
- parse_contract: validates raw dict into typed contract at ingress edge
- pack_contract: serializes contract to dict for egress edge (DB/HTTP)
- pack_stored/parse_stored: StoredEnvelope ↔ ContractModel helpers
- validate_schema_args: validates raw dict against a dynamically-created schema model
- Never call model_validate or model_dump scattered across codebase
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ValidationError

from contracts.base import ContractModel, StoredEnvelope


def parse_contract[C: ContractModel](model_cls: type[C], raw: dict[str, Any]) -> C:
    """Parse raw dict into typed contract. Raises ValidationError on bad input."""
    return model_cls.model_validate(raw)


def pack_contract(obj: ContractModel) -> dict[str, Any]:
    """Serialize a contract to a plain dict for DB/HTTP egress."""
    return obj.model_dump(mode="json")


def validate_schema_args(model_cls: type[BaseModel], raw: dict[str, Any]) -> dict[str, Any]:
    """Validate raw args against a dynamically-created schema model; return cleaned dict.

    Used by registry cache to validate tool args before network calls.
    The model_cls here is NOT a ContractModel; it is an ephemeral Pydantic model
    compiled from a JSON-schema (infra/mcp/registry.py model_from_schema).
    """
    return model_cls.model_validate(raw).model_dump()


def safe_parse_contract[C: ContractModel](
    model_cls: type[C], raw: dict[str, Any]
) -> tuple[C, None] | tuple[None, ValidationError]:
    """Parse without raising; returns (obj, None) or (None, error)."""
    try:
        return parse_contract(model_cls, raw), None
    except ValidationError as exc:
        return None, exc


def pack_stored(schema_id: str, schema_v: int, obj: ContractModel) -> StoredEnvelope:
    """Wrap a ContractModel into a StoredEnvelope for DB persistence."""
    return StoredEnvelope(schema_id=schema_id, schema_v=schema_v, body=pack_contract(obj))


def parse_stored[C: ContractModel](model_cls: type[C], envelope: StoredEnvelope) -> C:
    """Unwrap a StoredEnvelope into a typed ContractModel. Raises ValidationError on mismatch."""
    return parse_contract(model_cls, envelope.body)
