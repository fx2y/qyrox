"""Boundary codecs: single point of raw→contract conversion.

Rules:
- parse_contract: validates raw dict into typed contract at ingress edge
- pack_contract: serializes contract to dict for egress edge (DB/HTTP)
- Never call model_validate or model_dump scattered across codebase
"""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from contracts.base import ContractModel


def parse_contract[C: ContractModel](model_cls: type[C], raw: dict[str, Any]) -> C:
    """Parse raw dict into typed contract. Raises ValidationError on bad input."""
    return model_cls.model_validate(raw)


def pack_contract(obj: ContractModel) -> dict[str, Any]:
    """Serialize a contract to a plain dict for DB/HTTP egress."""
    return obj.model_dump(mode="json")


def safe_parse_contract[C: ContractModel](
    model_cls: type[C], raw: dict[str, Any]
) -> tuple[C, None] | tuple[None, ValidationError]:
    """Parse without raising; returns (obj, None) or (None, error)."""
    try:
        return parse_contract(model_cls, raw), None
    except ValidationError as exc:
        return None, exc
