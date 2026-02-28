"""Event envelope contracts: typed SSE/streaming event payloads."""

from contracts.base import ContractMeta, ContractModel

EVENT_CONTRACT_ID = "event"


class EventEnvelope(ContractModel):
    """Typed SSE event. data_payload is the contract-specific JSON body."""

    type: str  # e.g. "run.started", "step.done", "run.err"
    ts: float  # Unix timestamp
    run_id: str
    payload_meta: ContractMeta
    payload: dict[str, object]
