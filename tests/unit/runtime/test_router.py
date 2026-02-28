"""Unit tests for rules-first router, index, policy, and tool_plane pipeline.

All tests are pure (no MCP SDK, no DB). Uses fake ports.
"""

from __future__ import annotations

import pytest

from contracts.errors import Kind
from contracts.router import RouteReq, RouteResp
from contracts.tool_error import ToolErr
from contracts.tool_registry import ToolRow
from runtime.tooling.index import tool_index, tool_subset
from runtime.tooling.policy import (
    ACTIVE_CAP,
    activate,
    assert_prompt_budget,
    check_allowlist,
)
from runtime.tooling.router import RulesRouter, rule_route

# ─── fixtures ────────────────────────────────────────────────────────────────


def _rows(server: str, names: list[str]) -> list[ToolRow]:
    return [
        ToolRow(
            server=server,
            name=n,
            input_schema={"type": "object", "properties": {}},
            desc=f"Tool {n} description for {server}",
        )
        for n in names
    ]


WIKI_TOOLS = _rows("wiki_lookup", ["wiki_search", "wiki_fetch"])
DB_TOOLS = _rows("pg_server", ["pg_query", "pg_schema"])
ALL_TOOLS = WIKI_TOOLS + DB_TOOLS


# ─── tool_index ───────────────────────────────────────────────────────────────


class TestToolIndex:
    def test_returns_compressed_rows(self) -> None:
        idx = tool_index(WIKI_TOOLS)
        assert len(idx) == 2
        assert idx[0]["id"] == "wiki_lookup:wiki_search"
        assert "d" in idx[0]

    def test_desc_truncated_to_120(self) -> None:
        long_desc = "x" * 200
        rows = [ToolRow(server="s", name="t", input_schema={}, desc=long_desc)]
        idx = tool_index(rows)
        assert len(idx[0]["d"]) <= 120

    def test_no_schemas_in_index(self) -> None:
        idx = tool_index(ALL_TOOLS)
        for entry in idx:
            assert "inputSchema" not in entry
            assert "input_schema" not in entry


# ─── tool_subset ─────────────────────────────────────────────────────────────


class TestToolSubset:
    def test_filters_by_fullname(self) -> None:
        picked = {"wiki_lookup:wiki_search"}
        subset = tool_subset(ALL_TOOLS, picked)
        assert len(subset) == 1
        assert subset[0].name == "wiki_search"

    def test_empty_picked_returns_empty(self) -> None:
        assert tool_subset(ALL_TOOLS, set()) == []

    def test_unknown_fullname_ignored(self) -> None:
        subset = tool_subset(ALL_TOOLS, {"nonexistent:tool"})
        assert subset == []


# ─── policy: activate ────────────────────────────────────────────────────────


class TestActivate:
    def test_adds_up_to_cap(self) -> None:
        active: set[str] = set()
        candidates = [f"srv:tool{i}" for i in range(25)]
        result = activate(candidates, active)
        assert len(result) == ACTIVE_CAP

    def test_idempotent_for_existing(self) -> None:
        active = {"srv:existing"}
        activate(["srv:existing", "srv:new"], active)
        assert len(active) == 2

    def test_returns_same_set(self) -> None:
        active: set[str] = set()
        returned = activate(["a", "b"], active)
        assert returned is active


# ─── policy: check_allowlist ─────────────────────────────────────────────────


class TestCheckAllowlist:
    def test_none_allowlist_passes_all(self) -> None:
        names = ["a", "b", "c"]
        assert check_allowlist(names, None) == names

    def test_empty_allowlist_blocks_all(self) -> None:
        assert check_allowlist(["a", "b"], set()) == []

    def test_filters_correctly(self) -> None:
        result = check_allowlist(["a", "b", "c"], {"a", "c"})
        assert result == ["a", "c"]


# ─── policy: assert_prompt_budget ────────────────────────────────────────────


class TestAssertPromptBudget:
    def test_passes_within_budget(self) -> None:
        assert_prompt_budget("x" * 1000)  # no exception

    def test_fails_over_budget(self) -> None:
        with pytest.raises(AssertionError, match="prompt budget"):
            assert_prompt_budget("x" * 20_001)

    def test_custom_max(self) -> None:
        with pytest.raises(AssertionError):
            assert_prompt_budget("x" * 101, max_chars=100)


# ─── rule_route ───────────────────────────────────────────────────────────────


class TestRuleRoute:
    def test_wiki_keyword_selects_wiki_tools(self) -> None:
        fullnames = ["wiki_lookup:wiki_search", "pg_server:pg_query"]
        resp = rule_route("lookup wikipedia for Paris", fullnames)
        assert "wiki_lookup:wiki_search" in resp.promoted
        assert "pg_server:pg_query" not in resp.promoted

    def test_db_keyword_selects_db_tools(self) -> None:
        fullnames = ["wiki_lookup:wiki_search", "pg_server:pg_query"]
        resp = rule_route("run a sql database query", fullnames)
        assert "pg_server:pg_query" in resp.promoted

    def test_no_match_returns_empty_promoted(self) -> None:
        fullnames = ["wiki_lookup:wiki_search"]
        resp = rule_route("make a sandwich", fullnames)
        assert resp.promoted == []

    def test_respects_budget(self) -> None:
        fullnames = [f"wiki_lookup:tool{i}" for i in range(30)]
        resp = rule_route("wikipedia lookup", fullnames, budget=5)
        assert len(resp.promoted) <= 5

    def test_rationale_populated(self) -> None:
        resp = rule_route("wikipedia lookup", ["wiki_lookup:wiki_search"])
        assert resp.rationale


# ─── RulesRouter (async) ─────────────────────────────────────────────────────


class TestRulesRouter:
    @pytest.mark.asyncio
    async def test_route_fills_run_id_turn(self) -> None:
        router = RulesRouter()
        req = RouteReq(
            run_id="run-123",
            turn=2,
            query="wikipedia lookup",
            active_tool_names=["wiki_lookup:wiki_search"],
            budget=20,
        )
        resp = await router.route(req)
        assert resp.run_id == "run-123"
        assert resp.turn == 2

    @pytest.mark.asyncio
    async def test_route_returns_resp_contract(self) -> None:
        router = RulesRouter()
        req = RouteReq(
            run_id="r",
            turn=0,
            query="git repo",
            active_tool_names=["git_server:git_log"],
            budget=20,
        )
        resp = await router.route(req)
        assert isinstance(resp, RouteResp)


# ─── select_tools integration (pure fakes) ───────────────────────────────────


class FakeRegistry:
    def __init__(self, tools: list[ToolRow]) -> None:
        self._tools = tools

    async def list_tools(self, server: str) -> list[ToolRow] | ToolErr:
        return [t for t in self._tools if t.server == server]

    async def refresh(self, server: str) -> list[ToolRow] | ToolErr:
        return await self.list_tools(server)


class AllRouter:
    """Returns all fullnames as promoted (permissive router for tests)."""

    async def route(self, req: RouteReq) -> RouteResp:
        return RouteResp(
            run_id=req.run_id,
            turn=req.turn,
            promoted=req.active_tool_names,
            demoted=[],
            rationale="test: all tools promoted",
        )


class TestSelectTools:
    @pytest.mark.asyncio
    async def test_returns_subset_within_budget(self) -> None:
        from runtime.usecases.tool_plane import select_tools

        tools = _rows("wiki_lookup", [f"tool{i}" for i in range(25)])
        registry = FakeRegistry(tools)
        router = AllRouter()
        result = await select_tools(registry, router, "run-1", 0, "q", ["wiki_lookup"])
        assert not isinstance(result, ToolErr)
        assert len(result) <= ACTIVE_CAP

    @pytest.mark.asyncio
    async def test_allowlist_filters(self) -> None:
        from runtime.usecases.tool_plane import select_tools

        registry = FakeRegistry(WIKI_TOOLS + DB_TOOLS)
        router = AllRouter()
        allowlist = {"wiki_lookup:wiki_search"}
        result = await select_tools(
            registry,
            router,
            "run-1",
            0,
            "q",
            ["wiki_lookup", "pg_server"],
            allowlist=allowlist,
        )
        assert not isinstance(result, ToolErr)
        assert all(f"{t.server}:{t.name}" in allowlist for t in result)

    @pytest.mark.asyncio
    async def test_registry_error_propagated(self) -> None:
        from runtime.usecases.tool_plane import select_tools

        class ErrRegistry:
            async def list_tools(self, server: str) -> list[ToolRow] | ToolErr:
                return ToolErr(kind=Kind.TOOL, server=server, tool="", msg="fail")

            async def refresh(self, server: str) -> list[ToolRow] | ToolErr:
                return await self.list_tools(server)

        result = await select_tools(ErrRegistry(), AllRouter(), "r", 0, "q", ["s"])
        assert isinstance(result, ToolErr)

    @pytest.mark.asyncio
    async def test_prompt_budget_guard_raises_on_huge_schemas(self) -> None:
        from runtime.usecases.tool_plane import select_tools

        # Create tools with enormous schemas to blow budget
        big_schema = {
            "type": "object",
            "properties": {
                f"p{i}": {"type": "string", "description": "x" * 500} for i in range(100)
            },
        }
        tools = [
            ToolRow(server="s", name=f"t{i}", input_schema=big_schema, desc="d" * 399)
            for i in range(21)
        ]
        registry = FakeRegistry(tools)
        router = AllRouter()
        with pytest.raises(AssertionError, match="prompt budget"):
            await select_tools(registry, router, "r", 0, "q", ["s"])
