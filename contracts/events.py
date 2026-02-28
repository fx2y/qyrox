"""Event envelope contracts: typed SSE/streaming event payloads."""

from contracts.base import ContractMeta, ContractModel

EVENT_CONTRACT_ID = "event"


class EventEnvelope(ContractModel):
    """Typed SSE event projected from durable ledger rows.

    seq: monotonic integer for Last-Event-ID resume; stable across reconnects.
    """

    seq: int  # monotonic per-run sequence number; used as SSE event id
    type: str  # e.g. "run.started", "step.done", "run.err"
    ts: float  # Unix timestamp
    run_id: str
    payload_meta: ContractMeta
    payload: dict[str, object]
