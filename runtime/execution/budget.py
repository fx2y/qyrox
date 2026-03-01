"""Pure budget policy helpers: deterministic usage math and breach checks."""

from __future__ import annotations

from math import ceil

from contracts.execution import Budget, BudgetExceeded, Usage


def add_usage(used: Usage, delta: Usage) -> Usage:
    """Return immutable usage sum."""
    return Usage(
        tokens_in=used.tokens_in + delta.tokens_in,
        tokens_out=used.tokens_out + delta.tokens_out,
        tool_calls=used.tool_calls + delta.tool_calls,
        tool_bytes=used.tool_bytes + delta.tool_bytes,
        steps=used.steps + delta.steps,
        depth=used.depth + delta.depth,
        subcalls=used.subcalls + delta.subcalls,
    )


def check_budget(limit: Budget, used: Usage, where: str) -> BudgetExceeded | None:
    """Return first BudgetExceeded in canonical order, else None.

    Rule: limit<=0 disables that dimension (unbounded).
    """
    dims: tuple[tuple[str, int, int], ...] = (
        ("tokens", limit.tokens, used.tokens_in + used.tokens_out),
        ("steps", limit.steps, used.steps),
        ("tool_calls", limit.tool_calls, used.tool_calls),
        ("bytes", limit.bytes, used.tool_bytes),
        ("depth", limit.depth, used.depth),
        ("subcalls", limit.subcalls, used.subcalls),
    )
    for kind, hard_limit, current in dims:
        if hard_limit > 0 and current > hard_limit:
            return BudgetExceeded(kind=kind, limit=hard_limit, used=current, where=where)  # type: ignore[arg-type]
    return None


def watermark_hits(
    limit: Budget,
    used: Usage,
    *,
    ratio: float = 0.8,
) -> tuple[tuple[str, int, int], ...]:
    """Return dimensions that crossed watermark ratio but are not yet breached."""
    if ratio <= 0:
        ratio = 0.8
    dims: tuple[tuple[str, int, int], ...] = (
        ("tokens", limit.tokens, used.tokens_in + used.tokens_out),
        ("steps", limit.steps, used.steps),
        ("tool_calls", limit.tool_calls, used.tool_calls),
        ("bytes", limit.bytes, used.tool_bytes),
        ("depth", limit.depth, used.depth),
        ("subcalls", limit.subcalls, used.subcalls),
    )
    hits: list[tuple[str, int, int]] = []
    for kind, hard_limit, current in dims:
        if hard_limit <= 0:
            continue
        if current > hard_limit:
            continue
        threshold = ceil(hard_limit * ratio)
        if current >= threshold:
            hits.append((kind, current, hard_limit))
    return tuple(hits)
