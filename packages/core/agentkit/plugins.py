"""agentkit.plugins — entry-point loader with duplicate-id crash guard.

Usage:
    from agentkit.plugins import load
    providers = load("agentkit.tool_providers")
"""

from __future__ import annotations

from importlib.metadata import entry_points


def load(group: str) -> dict[str, object]:
    """Load all entry points for *group*; crash on duplicate id (fail-fast)."""
    eps = entry_points().select(group=group)
    out: dict[str, object] = {}
    for ep in eps:
        if ep.name in out:
            raise RuntimeError(
                f"Duplicate plugin id '{ep.name}' in group '{group}'. "
                "Each plugin id must be globally unique."
            )
        out[ep.name] = ep.load()
    return out


__all__ = ["load"]
