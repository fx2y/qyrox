"""Event envelope contracts: typed append-only event stream payloads.

Events are appended directly to the event table (not projected from rows).
seq is monotonic per-run; used as SSE Last-Event-ID.
"""

from typing import Literal

from contracts.base import ContractModel

EVENT_SCHEMA_ID = "event.envelope"
EVENT_SCHEMA_V = 2

NODE_EVENT_ID = "node.event"
NODE_EVENT_V = 1


class EventEnvelope(ContractModel):
    """Typed event stored as a row in the event table (ev jsonb column).

    seq: monotonic per-run sequence number; stable across reconnects.
    type: e.g. 'run.started', 'step.done', 'run.err'.
    run_id: FK to run table.
    payload: domain-specific event data (depends on type).
    """

    seq: int
    type: str
    ts: float
    run_id: str
    payload: dict[str, object]


class NodeEvent(ContractModel):
    """Typed node lifecycle event for PlanIR execution tracing.

    Emitted at node start/finish/fail; in_ref/out_ref carry typed artifact pointers.
    """

    node_id: str
    state: Literal["started", "finished", "failed"]
    in_ref: dict[str, object] | None = None   # packed NodeRef
    out_ref: dict[str, object] | None = None  # packed NodeRef
