"""agentkit.contracts — stable re-export of contracts package public surface.

Consumers use: from agentkit.contracts import ContractModel, RunStatus, ...
Never import from contracts.* directly in downstream code.
"""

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
    "Kind",
    "RunStatus",
    "StepKind",
    "pack_contract",
    "parse_contract",
]
