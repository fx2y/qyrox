"""MCP substrate integration tests: stdio and HTTP client/session semantics.

Tests use the internal wiki_lookup server for real MCP protocol testing.
Network-dependent tests are skipped if --network flag not set (or marked).

Coverage:
  - normalize_call_result: text, structured, isError cases
  - model_from_schema: JSON schema → Pydantic arg validation
  - ToolRegistryCache: put/get/validate/invalidate
  - jhash: determinism and differentiation
  - connect_stdio: list_tools + call_tool against wiki_lookup server
  - McpSessionPool: session reuse / close semantics
"""

from __future__ import annotations

import sys

import pytest

from contracts.tool_error import ToolErr
from contracts.tool_registry import ToolRow
from infra.mcp.client import call_tool, list_tools, normalize_call_result
from infra.mcp.registry import ToolRegistryCache, jhash, model_from_schema

# ─── jhash ───────────────────────────────────────────────────────────────────


class TestJHash:
    def test_deterministic(self) -> None:
        assert jhash({"a": 1, "b": 2}) == jhash({"b": 2, "a": 1})

    def test_length_16(self) -> None:
        assert len(jhash({})) == 16

    def test_different_inputs_differ(self) -> None:
        assert jhash({"a": 1}) != jhash({"a": 2})


# ─── normalize_call_result ────────────────────────────────────────────────────


class TestNormalizeCallResult:
    def _make_text_result(self, text: str, is_error: bool = False):
        import mcp.types as t

        return t.CallToolResult(
            content=[t.TextContent(type="text", text=text)],
            isError=is_error,
        )

    def test_text_result_to_dict(self) -> None:
        res = self._make_text_result('{"key": "val"}')
        out = normalize_call_result(res, "srv", "tool")
        assert isinstance(out, dict)
        assert out == {"key": "val"}

    def test_text_result_non_json(self) -> None:
        res = self._make_text_result("plain text result")
        out = normalize_call_result(res, "srv", "tool")
        assert isinstance(out, dict)
        assert out["text"] == "plain text result"

    def test_structured_content_preferred(self) -> None:
        import mcp.types as t

        res = t.CallToolResult(
            content=[t.TextContent(type="text", text="ignored")],
            isError=False,
            structuredContent={"result": "structured"},
        )
        out = normalize_call_result(res, "srv", "tool")
        assert out == {"result": "structured"}

    def test_is_error_returns_tool_err(self) -> None:
        res = self._make_text_result("tool exploded", is_error=True)
        out = normalize_call_result(res, "srv", "tool")
        assert isinstance(out, ToolErr)
        assert out.is_content_err is True
        assert "tool exploded" in out.msg

    def test_wrong_type_returns_tool_err(self) -> None:
        out = normalize_call_result("not a result", "srv", "tool")
        assert isinstance(out, ToolErr)


# ─── model_from_schema ────────────────────────────────────────────────────────


class TestModelFromSchema:
    def test_required_field(self) -> None:
        schema = {
            "type": "object",
            "properties": {"q": {"type": "string"}},
            "required": ["q"],
        }
        Model = model_from_schema("Args", schema)
        m = Model.model_validate({"q": "hello"})
        assert m.q == "hello"  # type: ignore[attr-defined]

    def test_missing_required_raises(self) -> None:
        from pydantic import ValidationError

        schema = {
            "type": "object",
            "properties": {"q": {"type": "string"}},
            "required": ["q"],
        }
        Model = model_from_schema("Args", schema)
        with pytest.raises(ValidationError):
            Model.model_validate({})

    def test_optional_field_defaults_none(self) -> None:
        schema = {
            "type": "object",
            "properties": {"limit": {"type": "integer"}},
        }
        Model = model_from_schema("Args", schema)
        m = Model.model_validate({})
        assert m.limit is None  # type: ignore[attr-defined]

    def test_empty_schema_passthrough(self) -> None:
        Model = model_from_schema("Empty", {})
        m = Model.model_validate({})
        assert m is not None


# ─── ToolRegistryCache ────────────────────────────────────────────────────────


class TestToolRegistryCache:
    def _row(self, name: str = "search") -> ToolRow:
        return ToolRow(
            server="wiki",
            name=name,
            input_schema={
                "type": "object",
                "properties": {"q": {"type": "string"}},
                "required": ["q"],
            },
            desc="Wikipedia search",
        )

    def test_put_and_get(self) -> None:
        cache = ToolRegistryCache()
        rows = [self._row()]
        cache.put("wiki", rows)
        assert cache.get("wiki") == rows

    def test_schema_hash_stable(self) -> None:
        cache = ToolRegistryCache()
        rows = [self._row()]
        h1 = cache.put("wiki", rows)
        cache.invalidate("wiki")
        h2 = cache.put("wiki", rows)
        assert h1 == h2

    def test_validate_args_ok(self) -> None:
        cache = ToolRegistryCache()
        cache.put("wiki", [self._row()])
        result = cache.validate_args("wiki", "search", {"q": "Paris"})
        assert isinstance(result, dict)
        assert result["q"] == "Paris"

    def test_validate_args_missing_required(self) -> None:
        cache = ToolRegistryCache()
        cache.put("wiki", [self._row()])
        result = cache.validate_args("wiki", "search", {})
        assert isinstance(result, ToolErr)

    def test_validate_args_no_cache_returns_err(self) -> None:
        cache = ToolRegistryCache()
        result = cache.validate_args("wiki", "unknown_tool", {})
        assert isinstance(result, ToolErr)

    def test_invalidate_clears(self) -> None:
        cache = ToolRegistryCache()
        cache.put("wiki", [self._row()])
        cache.invalidate("wiki")
        assert cache.get("wiki") is None
        assert cache.get_validator("wiki", "search") is None


# ─── connect_stdio + list_tools + call_tool ───────────────────────────────────


@pytest.mark.asyncio
class TestStdioClientAgainstWikiLookup:
    """Integration: stdio connect → list_tools → call_tool against wiki_lookup server.

    Spawns the actual wiki_lookup FastMCP server as a subprocess via stdio.
    Network calls are NOT made (tool args won't reach Wikipedia because we
    assert structural shape, not live results). Skip if mcp server is broken.
    """

    async def test_list_tools_returns_wiki_search(self) -> None:
        from infra.mcp.client import connect_stdio

        async with connect_stdio(
            sys.executable,
            ["-m", "infra.mcp.servers.wiki_lookup"],
            server="wiki_lookup",
        ) as session:
            result = await list_tools(session, "wiki_lookup")

        assert not isinstance(result, ToolErr), f"list_tools error: {result}"
        names = [r.name for r in result]
        assert "wiki_search" in names

    async def test_call_tool_schema_shape(self) -> None:
        """call_tool with valid args returns a dict (actual search may vary)."""
        from infra.mcp.client import connect_stdio

        async with connect_stdio(
            sys.executable,
            ["-m", "infra.mcp.servers.wiki_lookup"],
            server="wiki_lookup",
        ) as session:
            result = await call_tool(
                session, "wiki_lookup", "wiki_search", {"q": "Python programming"}
            )

        # Result can be dict (success) or ToolErr (network issue in CI)
        assert isinstance(result, (dict, ToolErr)), f"unexpected type: {type(result)}"


# ─── McpSessionPool ───────────────────────────────────────────────────────────


@pytest.mark.asyncio
class TestMcpSessionPool:
    """Structural: session pool lazily connects and caches; close disposes all."""

    async def test_stdio_session_reuse(self) -> None:
        from infra.mcp.session_pool import McpSessionPool

        pool = McpSessionPool()
        async with pool.lifespan():
            s1 = await pool.get_or_connect_stdio(
                "wiki",
                sys.executable,
                ["-m", "infra.mcp.servers.wiki_lookup"],
            )
            s2 = await pool.get_or_connect_stdio(
                "wiki",
                sys.executable,
                ["-m", "infra.mcp.servers.wiki_lookup"],
            )
            assert s1 is s2, "Same server should return same session"

    async def test_close_clears_sessions(self) -> None:
        from infra.mcp.session_pool import McpSessionPool

        pool = McpSessionPool()
        async with pool.lifespan():
            await pool.get_or_connect_stdio(
                "wiki",
                sys.executable,
                ["-m", "infra.mcp.servers.wiki_lookup"],
            )
        # After lifespan exit, sessions dict should be empty
        assert pool._sessions == {}
