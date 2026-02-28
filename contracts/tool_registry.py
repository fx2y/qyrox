"""Tool registry contracts: one record per MCP tool as cached from tools/list."""

from contracts.base import ContractModel

TOOL_REGISTRY_ID = "tool_registry"
TOOL_REGISTRY_V = 1


class ToolRow(ContractModel):
    """Immutable registry record for one MCP tool (populated from tools/list response).

    server: logical MCP server identifier (e.g. "wiki_lookup" or a URL).
    name: tool name as listed by the server.
    input_schema: raw JSON-schema dict of the tool's inputSchema.
    desc: human-readable tool description (empty string if not provided).
    version: optional tool version string.
    """

    server: str
    name: str
    input_schema: dict[str, object]
    desc: str = ""
    version: str = ""
