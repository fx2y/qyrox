"""MCP call audit contracts: typed record for every MCP tool invocation."""

from contracts.base import ContractModel
from contracts.errors import Err

MCP_CALL_ID = "mcp_call"
MCP_CALL_V = 1


class McpCallRecord(ContractModel):
    """Immutable audit record for one MCP tool call. Stored as artifact.

    server_name: logical MCP server identifier.
    tool_name: tool name as listed by the MCP server.
    """

    run_id: str
    step_idx: int
    server_name: str
    tool_name: str
    in_payload: dict[str, object]
    out_payload: dict[str, object] | None = None
    err: Err | None = None
