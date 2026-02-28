"""Tool-plane usecases: high-level operations over registry + router + invoker.

Usecases are independently testable without MCP SDK imports (only runtime ports).
Pipeline: route → allowlist → budget guard → inject subset → call.
"""

from __future__ import annotations

import json

from contracts.router import RouteReq, RouteResp
from contracts.tool_error import ToolErr
from contracts.tool_registry import ToolRow
from runtime.ports.router import ToolRouter
from runtime.ports.tools import ToolInvoker, ToolRegistry
from runtime.tooling.index import tool_index, tool_subset
from runtime.tooling.policy import (
    ACTIVE_CAP,
    activate,
    assert_prompt_budget,
    check_allowlist,
)


async def list_server_tools(
    registry: ToolRegistry,
    server: str,
) -> list[ToolRow] | ToolErr:
    """Return the cached tool list for a server, refreshing if needed."""
    return await registry.list_tools(server)


async def invoke_tool(
    invoker: ToolInvoker,
    server: str,
    tool: str,
    args: dict[str, object],
) -> dict[str, object] | ToolErr:
    """Invoke a tool via the invoker, returning normalized result or typed error."""
    return await invoker.call_tool(server, tool, args)


async def route_tools(
    router: ToolRouter,
    run_id: str,
    turn: int,
    query: str,
    active_tool_names: list[str],
    budget: int = ACTIVE_CAP,
) -> RouteResp:
    """Apply routing rules for the current turn.

    Returns promotion/demotion decisions; does not mutate any state.
    """
    req = RouteReq(
        run_id=run_id,
        turn=turn,
        query=query,
        active_tool_names=active_tool_names,
        budget=budget,
    )
    return await router.route(req)


async def select_tools(
    registry: ToolRegistry,
    router: ToolRouter,
    run_id: str,
    turn: int,
    query: str,
    servers: list[str],
    allowlist: set[str] | None = None,
    budget: int = ACTIVE_CAP,
) -> list[ToolRow] | ToolErr:
    """Full pipeline: fetch registry → route → allowlist → budget → return subset.

    1. Gather all tools from requested servers.
    2. Apply routing rules against compressed index to select fullnames.
    3. Filter by per-run allowlist (None = unrestricted).
    4. Cap to budget via activate().
    5. Assert prompt budget on serialized defs.
    6. Return ToolRow subset for injection.
    """
    all_tools: list[ToolRow] = []
    for server in servers:
        result = await registry.list_tools(server)
        if isinstance(result, ToolErr):
            return result
        all_tools.extend(result)

    # Compressed index for routing (no schemas exposed to router)
    index = tool_index(all_tools)
    all_fullnames = [entry["id"] for entry in index]

    # Route: get promoted fullnames
    resp = await route_tools(router, run_id, turn, query, all_fullnames, budget)
    selected_names: list[str] = resp.promoted if resp.promoted else all_fullnames

    # Allowlist filter
    allowed = check_allowlist(selected_names, allowlist)

    # Budget cap
    active: set[str] = set()
    activate(allowed, active)

    # Build final subset
    selected = tool_subset(all_tools, active)

    # Prompt budget guard: serialize defs as JSON and check size
    defs_text = json.dumps(
        [
            {"name": f"{t.server}:{t.name}", "desc": t.desc, "schema": t.input_schema}
            for t in selected
        ]
    )
    assert_prompt_budget(defs_text)

    return selected
