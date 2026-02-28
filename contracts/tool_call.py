"""Tool-call ledger contracts: typed I/O record for every tool invocation."""

from contracts.base import ContractMeta, ContractModel
from contracts.errors import Err

TOOL_CALL_CONTRACT_ID = "tool_call"


class ToolCallRecord(ContractModel):
    """Immutable ledger record for one tool invocation (input + output)."""

    id: str
    run_id: str
    step_id: str
    tool_id: str
    in_meta: ContractMeta
    in_payload: dict[str, object]
    out_meta: ContractMeta | None = None
    out_payload: dict[str, object] | None = None
    err: Err | None = None
