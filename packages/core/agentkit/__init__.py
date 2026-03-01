"""agentkit — stable public surface for qyrox core.

Stable: agentkit.contracts, agentkit.spi
Experimental: agentkit.experimental.*

Everything here is a re-export of the canonical qyrox modules
so consumers never import from deep paths (contracts.*, runtime.*, etc.).
Symbols are lazily loaded so core CLI commands work without contracts on path.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

__version__ = "0.1.0"

# Stable SPI is self-contained; always safe to import eagerly.
from agentkit.spi import Executor, Store, ToolProvider, TraceExporter

if TYPE_CHECKING:
    # Declared for type-checkers; runtime access goes via __getattr__.
    from contracts.base import ContractModel
    from contracts.codec import pack_contract, parse_contract
    from contracts.errors import Blame, Err, Kind
    from contracts.events import EventEnvelope
    from contracts.run import RunStatus
    from contracts.step import StepKind

__all__ = [
    "Blame",
    "ContractModel",
    "Err",
    "EventEnvelope",
    "Executor",
    "Kind",
    "RunStatus",
    "StepKind",
    "Store",
    "ToolProvider",
    "TraceExporter",
    "pack_contract",
    "parse_contract",
]

# Contracts re-exports are lazy to avoid hard dep on qyrox root in path
# when agentkit is used as a standalone CLI tool.
_CONTRACTS: dict[str, str] = {
    "ContractModel": "contracts.base",
    "Err": "contracts.errors",
    "Blame": "contracts.errors",
    "Kind": "contracts.errors",
    "EventEnvelope": "contracts.events",
    "RunStatus": "contracts.run",
    "StepKind": "contracts.step",
    "pack_contract": "contracts.codec",
    "parse_contract": "contracts.codec",
}


def __getattr__(name: str) -> object:
    if name in _CONTRACTS:
        import importlib
        mod = importlib.import_module(_CONTRACTS[name])
        obj = getattr(mod, name)
        globals()[name] = obj  # cache for subsequent access
        return obj
    raise AttributeError(f"module 'agentkit' has no attribute {name!r}")


