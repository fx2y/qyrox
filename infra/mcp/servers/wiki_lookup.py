"""Internal FastMCP server: Wikipedia lookup tool.

Exposes the existing infra.tools.lookup core as an MCP server.
No logic rewritten - only wired to FastMCP's tool registration and lifespan.

Run via stdio (for agent use):
    python -m infra.mcp.servers.wiki_lookup

Run via streamable-http (for remote use):
    python -m infra.mcp.servers.wiki_lookup --transport streamable-http --port 8001
"""

from __future__ import annotations

import sys
from contextlib import asynccontextmanager
from dataclasses import dataclass

import httpx
from mcp.server.fastmcp import Context, FastMCP

from infra.tools.lookup import _USER_AGENT, _lookup_once

# ─── lifespan: typed deps ─────────────────────────────────────────────────────


@dataclass
class WikiCtx:
    """Shared HTTP client for all tool calls in this server lifetime."""

    client: httpx.AsyncClient


@asynccontextmanager
async def _lifespan(server: FastMCP):
    async with httpx.AsyncClient(
        headers={"User-Agent": _USER_AGENT},
        follow_redirects=True,
        timeout=20,
    ) as client:
        yield WikiCtx(client=client)


# ─── FastMCP server ───────────────────────────────────────────────────────────

mcp = FastMCP(name="wiki_lookup", lifespan=_lifespan)


@mcp.tool()
async def wiki_search(q: str, ctx: Context) -> list[str]:
    """Search Wikipedia and return ranked text hits for the query.

    Returns up to 5 hits; each hit is "Title - description - excerpt".
    Returns an empty list if the query matches no pages.
    Raises an error string if the network call fails.
    """
    wiki_ctx: WikiCtx = ctx.request_context.lifespan_context
    query = q.strip()
    if not query:
        raise ValueError("query must not be empty")

    result = await _lookup_once(wiki_ctx.client, query)
    from contracts.errors import Err

    if isinstance(result, Err):
        raise RuntimeError(result.msg)
    return result.hits


# ─── entrypoint ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    transport = "stdio"
    _cli_args = sys.argv[1:]
    for _i, _arg in enumerate(_cli_args):
        if _arg == "--transport" and _i + 1 < len(_cli_args):
            transport = _cli_args[_i + 1]
    if transport == "streamable-http":
        mcp.run(transport="streamable-http")
    else:
        mcp.run(transport="stdio")
