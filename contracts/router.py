"""Router contracts: lightweight routing request/response (not durable call traces).

RouteReq/RouteResp live separately from McpCallRecord so router evolution
does not churn audit storage schema.
"""

from contracts.base import ContractModel

ROUTER_ID = "router"
ROUTER_V = 1


class RouteReq(ContractModel):
    """Router input: describe the current agent turn for tool selection."""

    run_id: str
    turn: int  # monotonic turn counter within the run
    query: str  # normalized user/agent query text for this turn
    active_tool_names: list[str]  # currently injected tools
    budget: int = 20  # max tools to keep active after routing


class RouteResp(ContractModel):
    """Router output: which tools to keep active and why (for audit).

    promoted: tool names moved from dormant to active.
    demoted: tool names moved from active to dormant.
    rationale: short text from rules-first router (no LLM required by default).
    """

    run_id: str
    turn: int
    promoted: list[str]
    demoted: list[str]
    rationale: str = ""
