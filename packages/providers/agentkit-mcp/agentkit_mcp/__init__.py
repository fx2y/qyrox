"""agentkit_mcp — MCP ToolProvider SPI wrapper.

Thin facade over infra.mcp adapter; implements agentkit.spi.ToolProvider.
Loaded via entry point: agentkit.tool_providers -> mcp
"""

from __future__ import annotations

from typing import Any


class MCPToolProvider:
    """Wraps infra.mcp session to satisfy agentkit.spi.ToolProvider."""

    id: str = "mcp"

    def __init__(self, server_url: str = "") -> None:
        self._server_url = server_url
        self._tools: list[Any] = []

    def list(self) -> list[Any]:
        """Return cached tool descriptors (call configure() first for live tools)."""
        return self._tools

    def call(self, tool_id: str, args: Any) -> Any:
        """Delegate to infra.mcp.client via _opt; raises RuntimeError if mcp not installed."""
        from collections.abc import Callable

        from agentkit._opt import _opt

        call_tool: Callable[..., Any] = _opt("infra.mcp.client:call_tool")  # type: ignore[assignment]
        return call_tool(tool_id, args)


__all__ = ["MCPToolProvider"]
