"""Runtime ports for the MCP tool plane: registry, router, session pool, invoker.

Runtime depends on these protocols; infra/mcp/ implements them.
Tests use fakes that satisfy these protocols without MCP SDK imports.
"""

from __future__ import annotations

from typing import Protocol

from contracts.tool_error import ToolErr
from contracts.tool_registry import ToolRow


class ToolRegistry(Protocol):
    """Look up cached tool rows for a given MCP server."""

    async def list_tools(self, server: str) -> list[ToolRow] | ToolErr:
        """Return cached tool list for server. Refreshes if cache is stale."""
        ...

    async def refresh(self, server: str) -> list[ToolRow] | ToolErr:
        """Force-refresh the tool list from the live MCP server."""
        ...


class ToolInvoker(Protocol):
    """Call a named tool on a named MCP server with validated args."""

    async def call_tool(
        self,
        server: str,
        tool: str,
        args: dict[str, object],
    ) -> dict[str, object] | ToolErr:
        """Invoke tool; return normalized result dict or typed error.

        Callers never see raw MCP content unions.
        Schema validation is performed before the network call.
        """
        ...
