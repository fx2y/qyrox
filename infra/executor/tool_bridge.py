"""Concrete ToolBridge adapter: MCP schema+routing+budget choke point."""

from __future__ import annotations

import orjson

from contracts.errors import Blame, Err, Kind
from contracts.execution import Budget, Usage
from contracts.tool_error import ToolErr
from infra.mcp.runtime_adapters import get_local_mcp_invoker
from runtime.execution.budget import add_usage, check_budget, watermark_hits
from runtime.ports.tools import ToolInvoker


class InfraToolBridge:
    """Production ToolBridge over ToolInvoker with per-run usage accounting."""

    def __init__(
        self,
        *,
        invoker: ToolInvoker | None = None,
        default_server: str = "wiki_lookup",
        budget: Budget | None = None,
        watermark_ratio: float = 0.8,
    ) -> None:
        self._invoker = invoker if invoker is not None else get_local_mcp_invoker()
        self._default_server = default_server
        self._budget = budget if budget is not None else Budget()
        self._used = Usage()
        self._watermark_ratio = watermark_ratio
        self._watermark_seen: set[str] = set()

    @property
    def used(self) -> Usage:
        return self._used

    def drain_watermarks(self) -> tuple[tuple[str, int, int], ...]:
        hits = watermark_hits(self._budget, self._used, ratio=self._watermark_ratio)
        out: list[tuple[str, int, int]] = []
        for kind, used, limit in hits:
            key = f"{kind}:{limit}"
            if key in self._watermark_seen:
                continue
            self._watermark_seen.add(key)
            out.append((kind, used, limit))
        return tuple(out)

    async def call(self, name: str, args: dict[str, object]) -> dict[str, object]:
        server, tool = _split_tool_name(name, self._default_server)
        invoked = await self._invoker.call_tool(server, tool, args)
        if isinstance(invoked, ToolErr):
            err = Err(
                kind=Kind.TOOL,
                retryable=invoked.retryable,
                blame=Blame.TOOL if invoked.is_content_err else Blame.SYS,
                msg=f"{invoked.server}:{invoked.tool}: {invoked.msg}",
            )
            raise RuntimeError(err.msg)

        delta = Usage(tool_calls=1, tool_bytes=len(orjson.dumps(invoked)))
        next_used = add_usage(self._used, delta)
        breach = check_budget(self._budget, next_used, "executor.tool_bridge")
        if breach is not None:
            raise RuntimeError(breach.as_err().msg)
        self._used = next_used
        return invoked


def _split_tool_name(name: str, default_server: str) -> tuple[str, str]:
    if ":" in name:
        server, tool = name.split(":", 1)
        if server and tool:
            return server, tool
    return default_server, name
