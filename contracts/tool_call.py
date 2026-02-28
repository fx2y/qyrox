"""Tool-call audit contracts: typed I/O record for every tool invocation."""

from contracts.base import ContractModel
from contracts.errors import Err

TOOL_CALL_ID = "tool_call"
TOOL_CALL_V = 2


class ToolCallRecord(ContractModel):
    """Immutable audit record for one tool invocation. Stored as artifact."""

    run_id: str
    step_idx: int
    tool_id: str
    in_payload: dict[str, object]
    out_payload: dict[str, object] | None = None
    err: Err | None = None
