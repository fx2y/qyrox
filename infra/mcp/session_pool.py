"""MCP session pool: per-run stateful session reuse for MCP servers.

Each run gets one session per server; sessions are created lazily and cached
for the run lifetime. Stateful session reuse is required for servers that
maintain conversation or auth context across tool calls.

Usage (inside a run):
    pool = McpSessionPool()
    async with pool.session("wiki_lookup", "stdio", command="python", args=[...]) as s:
        tools = await list_tools(s, "wiki_lookup")
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from typing import Literal

from mcp import ClientSession

from infra.mcp.client import connect_http, connect_stdio

_TransportKind = Literal["stdio", "http"]


class McpSessionPool:
    """Lazily connects and caches one ClientSession per (run_id, server) pair.

    Designed for single-run lifetime: create at start of run, close at end.
    Not thread-safe; async-safe within one event loop.
    """

    def __init__(self) -> None:
        self._sessions: dict[str, ClientSession] = {}
        self._stack = AsyncExitStack()

    async def get_or_connect_stdio(
        self,
        server: str,
        command: str,
        args: list[str],
    ) -> ClientSession:
        """Return cached session for server, or connect via stdio."""
        if server not in self._sessions:
            session = await self._stack.enter_async_context(connect_stdio(command, args, server))
            self._sessions[server] = session
        return self._sessions[server]

    async def get_or_connect_http(
        self,
        server: str,
        url: str,
    ) -> ClientSession:
        """Return cached session for server, or connect via HTTP."""
        if server not in self._sessions:
            session = await self._stack.enter_async_context(connect_http(url))
            self._sessions[server] = session
        return self._sessions[server]

    async def close(self) -> None:
        """Close all pooled sessions."""
        await self._stack.aclose()
        self._sessions.clear()

    @asynccontextmanager
    async def lifespan(self) -> AsyncIterator[None]:
        """Context manager that auto-closes the pool on exit."""
        try:
            yield
        finally:
            await self.close()
