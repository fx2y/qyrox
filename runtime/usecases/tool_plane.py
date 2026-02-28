"""Tool-plane usecases: high-level operations over registry + router + invoker.

Usecases are independently testable without MCP SDK imports (only runtime ports).
"""

from __future__ import annotations

from contracts.router import RouteReq, RouteResp
from contracts.tool_error import ToolErr
from contracts.tool_registry import ToolRow
from runtime.ports.router import ToolRouter
from runtime.ports.tools import ToolInvoker, ToolRegistry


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
    budget: int = 20,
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
