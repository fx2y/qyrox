"""Tool-plane policy: budget cap, allowlist enforcement, prompt-budget guard.

ACTIVE_CAP=20: max tools injected into model context per run (spec C3B.1).
activate(): fills active set up to cap; excess tools are silently dropped.
assert_prompt_budget(): fails hard if serialized tool defs exceed 20k chars.
check_allowlist(): returns only tool fullnames that pass per-run allowlist.
"""

from __future__ import annotations

ACTIVE_CAP: int = 20
_PROMPT_BUDGET_CHARS: int = 20_000


def activate(candidates: list[str], active: set[str]) -> set[str]:
    """Add candidates to active set up to ACTIVE_CAP; return updated set.

    Idempotent: already-active tools are not counted twice.
    Excess candidates are silently dropped (fail-safe: never exceed cap).
    """
    for name in candidates:
        if len(active) >= ACTIVE_CAP:
            break
        active.add(name)
    return active


def check_allowlist(
    tool_fullnames: list[str],
    allowlist: set[str] | None,
) -> list[str]:
    """Filter tool fullnames to those permitted by the run's allowlist.

    allowlist=None means no restriction (all tools allowed).
    allowlist=set() means no tools allowed (fully locked down).
    """
    if allowlist is None:
        return tool_fullnames
    return [name for name in tool_fullnames if name in allowlist]


def assert_prompt_budget(tool_defs_text: str, max_chars: int = _PROMPT_BUDGET_CHARS) -> None:
    """Raise AssertionError if serialized tool defs exceed max_chars.

    Called before model injection; prevents prompt bloat (spec C3B.5).
    """
    actual = len(tool_defs_text)
    assert actual <= max_chars, (
        f"tool defs text ({actual} chars) exceeds prompt budget ({max_chars} chars); "
        "reduce active tool count or shorten descriptions"
    )
