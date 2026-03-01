"""Tests: pure budget policy funcs (C4E.1/C4E.6)."""

from __future__ import annotations

from contracts.execution import Budget, Usage
from runtime.execution.budget import add_usage, check_budget, watermark_hits


def test_add_usage_is_fieldwise_sum() -> None:
    u1 = Usage(tokens_in=1, tokens_out=2, tool_calls=3, tool_bytes=4, steps=5, depth=1, subcalls=2)
    u2 = Usage(
        tokens_in=10, tokens_out=20, tool_calls=30, tool_bytes=40, steps=50, depth=2, subcalls=3
    )
    out = add_usage(u1, u2)
    assert out.tokens_in == 11
    assert out.tokens_out == 22
    assert out.tool_calls == 33
    assert out.tool_bytes == 44
    assert out.steps == 55
    assert out.depth == 3
    assert out.subcalls == 5


def test_check_budget_returns_first_breach_in_canonical_order() -> None:
    limit = Budget(tokens=10, steps=10, tool_calls=1)
    used = Usage(tokens_in=7, tokens_out=5, steps=11, tool_calls=2)
    breach = check_budget(limit, used, "test.where")
    assert breach is not None
    assert breach.kind == "tokens"  # first in canonical order
    assert breach.where == "test.where"


def test_check_budget_limit_zero_disables_dimension() -> None:
    limit = Budget(tokens=0, tool_calls=1)
    used = Usage(tokens_in=100, tokens_out=100, tool_calls=1)
    breach = check_budget(limit, used, "x")
    assert breach is None


def test_check_budget_tool_calls_breach() -> None:
    limit = Budget(tool_calls=2)
    used = Usage(tool_calls=3)
    breach = check_budget(limit, used, "executor.tool")
    assert breach is not None
    assert breach.kind == "tool_calls"
    assert breach.limit == 2
    assert breach.used == 3


def test_check_budget_bytes_breach() -> None:
    limit = Budget(bytes=8)
    used = Usage(tool_bytes=9)
    breach = check_budget(limit, used, "executor.tool")
    assert breach is not None
    assert breach.kind == "bytes"


def test_watermark_hits_returns_crossed_dims_once_per_eval() -> None:
    limit = Budget(tokens=100, steps=10, tool_calls=5)
    used = Usage(tokens_in=30, tokens_out=50, steps=8, tool_calls=1)
    hits = watermark_hits(limit, used, ratio=0.8)
    assert ("tokens", 80, 100) in hits
    assert ("steps", 8, 10) in hits
    assert all(kind != "tool_calls" for kind, _, _ in hits)
