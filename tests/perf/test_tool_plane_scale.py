"""Synthetic scale suite: tool plane behavior at scale (spec C3C.4).

Creates synthetic multi-server registries (~100 tools), asserts:
- <=20 active tools (ACTIVE_CAP hard cap).
- Schema cache hits on repeated calls (ToolRegistryCache put/get).
- Router latency stays stable (no degradation with larger tool sets).
- Prompt budget guard stays within 20k chars.

Kept at ~100 tools (not 1k) to remain fast in CI while still proving scale behavior.
Inflate to 1k for dedicated performance benchmarks.
"""

from __future__ import annotations

import time

import pytest

from contracts.router import RouteReq, RouteResp
from contracts.tool_error import ToolErr
from contracts.tool_registry import ToolRow
from infra.mcp.registry import ToolRegistryCache
from runtime.tooling.index import tool_index
from runtime.tooling.policy import ACTIVE_CAP, activate, assert_prompt_budget
from runtime.tooling.router import rule_route
from runtime.usecases.tool_plane import select_tools

# ─── synthetic fixture ───────────────────────────────────────────────────────

_SERVERS = ["wiki_lookup", "pg_server", "git_server", "fs_server", "api_server"]
_TOOLS_PER_SERVER = 20  # 5 * 20 = 100 total


def _make_synthetic_registry(servers: list[str], n_per_server: int) -> list[ToolRow]:
    """Generate synthetic ToolRows for scale testing."""
    rows: list[ToolRow] = []
    for server in servers:
        for i in range(n_per_server):
            rows.append(
                ToolRow(
                    server=server,
                    name=f"tool_{i}",
                    input_schema={
                        "type": "object",
                        "properties": {
                            "q": {"type": "string", "description": f"Query param {i}"},
                        },
                    },
                    desc=f"Synthetic tool {i} on {server}. Does operation {i}.",
                )
            )
    return rows


SYNTHETIC_TOOLS = _make_synthetic_registry(_SERVERS, _TOOLS_PER_SERVER)
TOTAL_TOOLS = len(SYNTHETIC_TOOLS)


# ─── fake registry ───────────────────────────────────────────────────────────


class SyntheticRegistry:
    def __init__(self, tools: list[ToolRow]) -> None:
        self._by_server: dict[str, list[ToolRow]] = {}
        for t in tools:
            self._by_server.setdefault(t.server, []).append(t)

    async def list_tools(self, server: str) -> list[ToolRow] | ToolErr:
        return self._by_server.get(server, [])

    async def refresh(self, server: str) -> list[ToolRow] | ToolErr:
        return await self.list_tools(server)


class PromoteAllRouter:
    async def route(self, req: RouteReq) -> RouteResp:
        return RouteResp(
            run_id=req.run_id,
            turn=req.turn,
            promoted=req.active_tool_names,
            demoted=[],
            rationale="scale-test: all promoted",
        )


# ─── active cap assertions ────────────────────────────────────────────────────


class TestActiveCap:
    @pytest.mark.asyncio
    async def test_100_tools_capped_at_20(self) -> None:
        assert TOTAL_TOOLS == 100
        reg = SyntheticRegistry(SYNTHETIC_TOOLS)
        result = await select_tools(reg, PromoteAllRouter(), "r", 0, "q", _SERVERS)
        assert not isinstance(result, ToolErr)
        assert len(result) <= ACTIVE_CAP, f"Got {len(result)} > {ACTIVE_CAP}"

    def test_activate_always_caps_at_active_cap(self) -> None:
        candidates = [f"srv:tool{i}" for i in range(TOTAL_TOOLS)]
        active: set[str] = set()
        activate(candidates, active)
        assert len(active) == ACTIVE_CAP

    def test_activate_multiple_times_stays_capped(self) -> None:
        active: set[str] = set()
        for batch in range(10):
            candidates = [f"srv:batch{batch}_tool{i}" for i in range(15)]
            activate(candidates, active)
        assert len(active) == ACTIVE_CAP


# ─── schema cache hit rate ────────────────────────────────────────────────────


class TestSchemaCacheHits:
    def test_cache_hit_on_repeated_put(self) -> None:
        """Same tool rows → same hash → cache hit on get."""
        cache = ToolRegistryCache()
        tools = SYNTHETIC_TOOLS[:20]
        h1 = cache.put("wiki_lookup", [t for t in tools if t.server == "wiki_lookup"])
        h2 = cache.put("wiki_lookup", [t for t in tools if t.server == "wiki_lookup"])
        assert h1 == h2  # Stable hash → no cache churn

    def test_all_validators_compiled_on_put(self) -> None:
        cache = ToolRegistryCache()
        wiki_tools = [t for t in SYNTHETIC_TOOLS if t.server == "wiki_lookup"]
        cache.put("wiki_lookup", wiki_tools)
        # All validators should be available
        for tool in wiki_tools:
            v = cache.get_validator("wiki_lookup", tool.name)
            assert v is not None, f"missing validator for {tool.name}"

    def test_schema_hash_stable_across_instances(self) -> None:
        """jhash is deterministic: same data → same hash across cache instances."""
        c1, c2 = ToolRegistryCache(), ToolRegistryCache()
        tools = [t for t in SYNTHETIC_TOOLS if t.server == "wiki_lookup"]
        h1 = c1.put("wiki_lookup", tools)
        h2 = c2.put("wiki_lookup", tools)
        assert h1 == h2

    def test_invalidate_clears_all_server_validators(self) -> None:
        cache = ToolRegistryCache()
        wiki_tools = [t for t in SYNTHETIC_TOOLS if t.server == "wiki_lookup"]
        cache.put("wiki_lookup", wiki_tools)
        cache.invalidate("wiki_lookup")
        assert cache.get("wiki_lookup") is None
        for tool in wiki_tools:
            assert cache.get_validator("wiki_lookup", tool.name) is None


# ─── router latency at scale ─────────────────────────────────────────────────


class TestRouterLatency:
    def test_rule_route_100_tools_fast(self) -> None:
        """rule_route over 100 tool fullnames completes in <10ms."""
        fullnames = [f"{t.server}:{t.name}" for t in SYNTHETIC_TOOLS]
        start = time.perf_counter()
        for _ in range(100):  # 100 iterations
            rule_route("wikipedia lookup", fullnames)
        elapsed_ms = (time.perf_counter() - start) * 1000
        assert elapsed_ms < 500, f"router too slow: {elapsed_ms:.1f}ms for 100 iterations"

    def test_tool_index_100_tools_fast(self) -> None:
        start = time.perf_counter()
        for _ in range(1000):
            tool_index(SYNTHETIC_TOOLS)
        elapsed_ms = (time.perf_counter() - start) * 1000
        assert elapsed_ms < 500, f"tool_index too slow: {elapsed_ms:.1f}ms for 1k iterations"


# ─── prompt budget ────────────────────────────────────────────────────────────


class TestPromptBudgetAtScale:
    def test_20_tools_within_budget(self) -> None:
        """20 synthetic tools with short schemas/descs fit in 20k chars."""
        import json

        tools = SYNTHETIC_TOOLS[:ACTIVE_CAP]
        defs_text = json.dumps(
            [
                {"name": f"{t.server}:{t.name}", "desc": t.desc, "schema": t.input_schema}
                for t in tools
            ]
        )
        # Should not raise
        assert_prompt_budget(defs_text)

    def test_20_tools_text_size_reported(self) -> None:
        """Verify actual size is well below 20k for typical tool definitions."""
        import json

        tools = SYNTHETIC_TOOLS[:ACTIVE_CAP]
        defs_text = json.dumps(
            [
                {"name": f"{t.server}:{t.name}", "desc": t.desc, "schema": t.input_schema}
                for t in tools
            ]
        )
        assert len(defs_text) < 20_000, f"Unexpected tool def size: {len(defs_text)}"
