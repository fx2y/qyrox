"""Runtime port for tool routing: rules-first tool set selection.

Router decisions stay lightweight (no LLM required by default).
RouteReq/RouteResp contracts keep router chatter out of durable call storage.
"""

from __future__ import annotations

from typing import Protocol

from contracts.router import RouteReq, RouteResp


class ToolRouter(Protocol):
    """Select which tools to keep active for the current turn."""

    async def route(self, req: RouteReq) -> RouteResp:
        """Apply routing rules; return promotion/demotion decisions.

        Default implementation (C3A): identity router (no changes).
        C3B+ will add allowlist filtering and LLM-based routing.
        """
        ...
