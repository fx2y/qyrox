"""Tests: InfraToolBridge schema-routing-budget choke point."""

from __future__ import annotations

import pytest

from contracts.errors import Kind
from contracts.execution import Budget
from contracts.tool_error import ToolErr
from infra.executor.tool_bridge import InfraToolBridge


class _FakeInvoker:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.calls: list[tuple[str, str, dict[str, object]]] = []

    async def call_tool(self, server: str, tool: str, args: dict[str, object]):
        self.calls.append((server, tool, args))
        if self.fail:
            return ToolErr(kind=Kind.TOOL, server=server, tool=tool, msg="boom")
        return {"ok": True, "echo": args}


@pytest.mark.asyncio
async def test_tool_bridge_splits_server_prefix() -> None:
    inv = _FakeInvoker()
    bridge = InfraToolBridge(invoker=inv, default_server="wiki_lookup")

    out = await bridge.call("other:search", {"q": "x"})

    assert out["ok"] is True
    assert inv.calls == [("other", "search", {"q": "x"})]


@pytest.mark.asyncio
async def test_tool_bridge_uses_default_server() -> None:
    inv = _FakeInvoker()
    bridge = InfraToolBridge(invoker=inv, default_server="wiki_lookup")

    _ = await bridge.call("search", {"q": "x"})

    assert inv.calls == [("wiki_lookup", "search", {"q": "x"})]


@pytest.mark.asyncio
async def test_tool_bridge_budget_breach_raises() -> None:
    inv = _FakeInvoker()
    bridge = InfraToolBridge(invoker=inv, budget=Budget(tool_calls=1))

    await bridge.call("search", {"q": "a"})
    with pytest.raises(RuntimeError, match=r"budget\.tool_calls exceeded"):
        await bridge.call("search", {"q": "b"})


@pytest.mark.asyncio
async def test_tool_bridge_maps_tool_err_to_runtime_error() -> None:
    inv = _FakeInvoker(fail=True)
    bridge = InfraToolBridge(invoker=inv)

    with pytest.raises(RuntimeError, match="boom"):
        await bridge.call("search", {"q": "x"})
