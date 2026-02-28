"""Tool error contracts: normalized errors from MCP tool calls."""

from contracts.base import ContractModel
from contracts.errors import Kind

TOOL_ERR_ID = "tool_err"
TOOL_ERR_V = 1


class ToolErr(ContractModel):
    """Normalized error from an MCP tool call.

    kind: maps to contracts.errors.Kind for consistent error routing.
    server: MCP server that raised the error.
    tool: tool name that raised the error.
    msg: human-readable error message.
    retryable: True if the caller may retry without code change.
    is_content_err: True if the MCP CallToolResult.isError flag was set
        (tool executed but returned an error result, not a transport fault).
    """

    kind: Kind
    server: str
    tool: str
    msg: str
    retryable: bool = False
    is_content_err: bool = False
