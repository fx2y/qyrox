"""Upcast registry: explicit, tested schema migration for versioned contracts."""

from __future__ import annotations

from typing import Any

type UpcasterFn = Any  # (dict) -> dict

_registry: dict[tuple[str, int, int], UpcasterFn] = {}


def register_upcast(contract_id: str, from_v: int, to_v: int, fn: UpcasterFn) -> None:
    """Register a migration function from from_v → to_v for contract_id."""
    if to_v != from_v + 1:
        raise ValueError(f"Upcasters must be sequential; got {from_v}→{to_v}")
    _registry[(contract_id, from_v, to_v)] = fn


def upcast(contract_id: str, payload: dict[str, Any], from_v: int, to_v: int) -> dict[str, Any]:
    """Apply registered upcasters from from_v up to to_v (inclusive chain)."""
    if from_v == to_v:
        return payload
    result = dict(payload)
    for v in range(from_v, to_v):
        key = (contract_id, v, v + 1)
        if key not in _registry:
            raise KeyError(f"No upcaster registered for {contract_id} v{v}→v{v + 1}")
        result = _registry[key](result)
    return result
