"""MCP lookup server integration tests: list/call against real wiki_lookup server.

Tests cover:
  - Server starts cleanly via stdio
  - wiki_search tool is advertised
  - wiki_search tool schema has correct shape
  - Registry cache populated from live list_tools
"""

from __future__ import annotations

import sys

import pytest

from contracts.tool_error import ToolErr
from infra.mcp.client import connect_stdio, list_tools
from infra.mcp.registry import ToolRegistryCache


@pytest.mark.asyncio
async def test_wiki_lookup_server_lists_one_tool() -> None:
    """wiki_lookup server advertises exactly one tool: wiki_search."""
    async with connect_stdio(
        sys.executable,
        ["-m", "infra.mcp.servers.wiki_lookup"],
        server="wiki_lookup",
    ) as session:
        tools = await list_tools(session, "wiki_lookup")

    assert not isinstance(tools, ToolErr), f"list_tools error: {tools}"
    assert len(tools) == 1
    assert tools[0].name == "wiki_search"
    assert tools[0].server == "wiki_lookup"


@pytest.mark.asyncio
async def test_wiki_search_tool_has_q_parameter() -> None:
    """wiki_search inputSchema has a required 'q' string parameter."""
    async with connect_stdio(
        sys.executable,
        ["-m", "infra.mcp.servers.wiki_lookup"],
        server="wiki_lookup",
    ) as session:
        tools = await list_tools(session, "wiki_lookup")

    assert not isinstance(tools, ToolErr)
    tool = tools[0]
    schema = tool.input_schema
    assert "properties" in schema, f"schema missing properties: {schema}"
    props = schema["properties"]
    assert isinstance(props, dict)
    assert "q" in props


@pytest.mark.asyncio
async def test_registry_cache_populated_from_server() -> None:
    """ToolRegistryCache.put() stores server tools and validator compiles correctly."""
    async with connect_stdio(
        sys.executable,
        ["-m", "infra.mcp.servers.wiki_lookup"],
        server="wiki_lookup",
    ) as session:
        tools = await list_tools(session, "wiki_lookup")

    assert not isinstance(tools, ToolErr)

    cache = ToolRegistryCache()
    schema_hash = cache.put("wiki_lookup", tools)

    assert len(schema_hash) == 16
    assert cache.get("wiki_lookup") == tools

    # Arg validation with correct args should succeed
    result = cache.validate_args("wiki_lookup", "wiki_search", {"q": "test"})
    assert isinstance(result, dict), f"expected dict, got: {result}"
    assert result.get("q") == "test"

    # Arg validation with missing required arg should fail
    err = cache.validate_args("wiki_lookup", "wiki_search", {})
    assert isinstance(err, ToolErr), f"expected ToolErr, got: {err}"
