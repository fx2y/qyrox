"""Runtime-facing MCP tool-plane adapters used by the durable model path."""

from __future__ import annotations

from functools import lru_cache

from contracts.errors import Kind
from contracts.tool_error import ToolErr
from runtime.tooling.router import RulesRouter

_WIKI_SERVER = "wiki_lookup"
_WIKI_CMD = "python"
_WIKI_ARGS = ["-m", "infra.mcp.servers.wiki_lookup"]


def _server_stdio(server: str) -> tuple[str, list[str]] | ToolErr:
    if server == _WIKI_SERVER:
        return _WIKI_CMD, list(_WIKI_ARGS)
    return ToolErr(kind=Kind.TOOL, server=server, tool="", msg=f"unknown MCP server: {server}")


class LocalMcpRegistry:
    """Simple stdio-backed ToolRegistry with schema cache."""

    def __init__(self) -> None:
        from infra.mcp.registry import ToolRegistryCache

        self._cache = ToolRegistryCache()

    async def list_tools(self, server: str):
        cached = self._cache.get(server)
        if cached is not None:
            return cached
        return await self.refresh(server)

    async def refresh(self, server: str):
        from infra.mcp.client import connect_stdio, list_tools

        stdio = _server_stdio(server)
        if isinstance(stdio, ToolErr):
            return stdio
        command, args = stdio
        async with connect_stdio(command, args, server) as session:
            rows = await list_tools(session, server)
            if isinstance(rows, ToolErr):
                return rows
            self._cache.put(server, rows)
            return rows

    def validate_args(self, server: str, tool: str, args: dict[str, object]):
        return self._cache.validate_args(server, tool, args)


class LocalMcpInvoker:
    """Simple stdio-backed ToolInvoker with schema validation via shared cache."""

    def __init__(self, registry: LocalMcpRegistry) -> None:
        self._registry = registry

    async def call_tool(
        self,
        server: str,
        tool: str,
        args: dict[str, object],
    ):
        from infra.mcp.client import call_tool, connect_stdio

        # Ensure tool schemas are cached for arg validation.
        refreshed = await self._registry.refresh(server)
        if isinstance(refreshed, ToolErr):
            return refreshed

        validated = self._registry.validate_args(server, tool, args)
        if isinstance(validated, ToolErr):
            return validated

        stdio = _server_stdio(server)
        if isinstance(stdio, ToolErr):
            return stdio
        command, stdio_args = stdio
        async with connect_stdio(command, stdio_args, server) as session:
            return await call_tool(session, server, tool, validated)


@lru_cache
def get_local_mcp_registry() -> LocalMcpRegistry:
    return LocalMcpRegistry()


@lru_cache
def get_local_mcp_invoker() -> LocalMcpInvoker:
    return LocalMcpInvoker(get_local_mcp_registry())


@lru_cache
def get_rules_router() -> RulesRouter:
    return RulesRouter()
