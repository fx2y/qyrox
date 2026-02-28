"""Rules-first tool router: deterministic domain routing, no LLM required by default.

DOMAIN_RULES: ordered list of (keyword, server_prefix) pairs.
First matching rule wins. Falls back to "all tools in budget" if no rule fires.

Implements ToolRouter protocol (runtime/ports/router.py).
"""

from __future__ import annotations

import re

from contracts.router import RouteReq, RouteResp
from runtime.tooling.policy import ACTIVE_CAP

# Domain rules: (keyword_pattern, server_prefix).
# First match wins; case-insensitive.
DOMAIN_RULES: list[tuple[str, str]] = [
    (r"\b(wiki|wikipedia|encyclop|lookup)\b", "wiki_lookup"),
    (r"\b(db|database|sql|postgres|query|table)\b", "pg_server"),
    (r"\b(git|repo|commit|branch|pr|pull request)\b", "git_server"),
    (r"\b(file|read|write|fs|filesystem)\b", "fs_server"),
]


def rule_route(query: str, available_fullnames: list[str], budget: int = ACTIVE_CAP) -> RouteResp:
    """Apply domain rules to select tools from available_fullnames.

    Returns promotion=matched tools (up to budget), demoted=[] from rules.
    If no rule fires, returns empty promotion (no tools added by rules).
    """
    q = query.lower()
    promoted: list[str] = []
    matched_prefix: str | None = None

    for pattern, prefix in DOMAIN_RULES:
        if re.search(pattern, q):
            matched_prefix = prefix
            break

    if matched_prefix:
        matched = [n for n in available_fullnames if matched_prefix in n]
        promoted = matched[:budget]
        rationale = f"rule matched prefix={matched_prefix!r} for query {query[:60]!r}"
    else:
        rationale = "no rule matched; no tools promoted by rules"

    return RouteResp(
        run_id="",  # caller fills in run_id
        turn=0,  # caller fills in turn
        promoted=promoted,
        demoted=[],
        rationale=rationale,
    )


class RulesRouter:
    """Stateless rules-first ToolRouter implementation.

    route() applies DOMAIN_RULES and returns which tools to add/remove.
    No LLM call; deterministic and testable.
    """

    async def route(self, req: RouteReq) -> RouteResp:
        """Route by domain rules; fill run_id/turn from req."""
        available = [n for n in req.active_tool_names]  # router sees current active set
        # Compute promoted from dormant not yet active
        resp = rule_route(req.query, available, req.budget)
        return RouteResp(
            run_id=req.run_id,
            turn=req.turn,
            promoted=resp.promoted,
            demoted=resp.demoted,
            rationale=resp.rationale,
        )
