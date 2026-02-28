"""Canonical MCP client adapter: stdio and streamable-http transports.

Single seam for all MCP tool server interactions. Both transports share one
normalized result model. Raw MCP types never escape this module.

Usage:
    async with connect_stdio("python", ["-m", "infra.mcp.servers.wiki_lookup"]) as session:
        tools = await list_tools(session)
        result = await call_tool(session, "wiki_search", {"q": "Paris"})
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client

from contracts.errors import Kind
from contracts.tool_error import ToolErr
from contracts.tool_registry import ToolRow

# ─── result normalizer ────────────────────────────────────────────────────────


def normalize_call_result(
    res: object,
    server: str,
    tool: str,
) -> dict[str, object] | ToolErr:
    """Normalize a raw mcp.types.CallToolResult to a stable dict.

    Preference: structuredContent > texts[0] parsed as JSON > {text: joined_texts}.
    isError flag → ToolErr with is_content_err=True.
    """
    import json

    import mcp.types as t

    if not isinstance(res, t.CallToolResult):
        return ToolErr(
            kind=Kind.TOOL,
            server=server,
            tool=tool,
            msg=f"unexpected result type: {type(res).__name__}",
        )

    # Content error (tool executed but reported failure)
    if res.isError:
        texts = [c.text for c in res.content if isinstance(c, t.TextContent)]
        return ToolErr(
            kind=Kind.TOOL,
            server=server,
            tool=tool,
            msg=" ".join(texts) or "tool returned isError",
            is_content_err=True,
        )

    # Prefer structuredContent (machine-readable primary)
    structured = getattr(res, "structuredContent", None)
    if structured and isinstance(structured, dict):
        return dict(structured)

    # Extract text parts
    texts = [c.text for c in res.content if isinstance(c, t.TextContent)]
    if len(texts) == 1:
        # Try to parse as JSON (tool may return JSON text)
        try:
            parsed = json.loads(texts[0])
            if isinstance(parsed, dict):
                return parsed
        except (json.JSONDecodeError, TypeError):
            pass
    return {"text": "\n".join(texts)}


# ─── tool list normalizer ─────────────────────────────────────────────────────


def _tool_to_row(tool: object, server: str) -> ToolRow:
    """Convert mcp.types.Tool to a ToolRow contract."""
    import mcp.types as t

    if not isinstance(tool, t.Tool):
        raise TypeError(f"expected Tool, got {type(tool)}")
    return ToolRow(
        server=server,
        name=tool.name,
        input_schema=dict(tool.inputSchema) if tool.inputSchema else {},
        desc=tool.description or "",
    )


# ─── shared session operations ────────────────────────────────────────────────


async def list_tools(session: ClientSession, server: str) -> list[ToolRow] | ToolErr:
    """List tools from an already-initialized MCP session."""
    try:
        result = await session.list_tools()
        return [_tool_to_row(t, server) for t in result.tools]
    except Exception as exc:
        return ToolErr(
            kind=Kind.TOOL,
            server=server,
            tool="",
            msg=f"list_tools failed: {exc}",
            retryable=True,
        )


async def call_tool(
    session: ClientSession,
    server: str,
    tool: str,
    args: dict[str, object],
) -> dict[str, object] | ToolErr:
    """Call a tool on an already-initialized MCP session; normalize result."""
    try:
        raw = await session.call_tool(tool, args)
        return normalize_call_result(raw, server, tool)
    except Exception as exc:
        return ToolErr(
            kind=Kind.TOOL,
            server=server,
            tool=tool,
            msg=f"call_tool failed: {exc}",
            retryable=True,
        )


# ─── transport context managers ───────────────────────────────────────────────


@asynccontextmanager
async def connect_stdio(
    command: str,
    args: list[str],
    server: str = "",
) -> AsyncIterator[ClientSession]:
    """Connect to a local MCP server over stdio; yield initialized ClientSession.

    server: logical name for error reporting (defaults to command).
    """
    params = StdioServerParameters(command=command, args=args)
    async with stdio_client(params) as (r, w), ClientSession(r, w) as session:
        await session.initialize()
        yield session


@asynccontextmanager
async def connect_http(
    url: str,
) -> AsyncIterator[ClientSession]:
    """Connect to a remote MCP server over streamable-http; yield initialized session."""
    async with streamable_http_client(url) as (r, w, _), ClientSession(r, w) as session:
        await session.initialize()
        yield session
