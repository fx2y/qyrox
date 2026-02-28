"""Compressed tool index for routing: minimal {fullname, short_desc} per tool.

Keeps routing cheap: model/rules only see compact index, never full schemas.
fullname convention: "{server}:{tool_name}" (spec C3.S22).
"""

from __future__ import annotations

from contracts.tool_registry import ToolRow

_DESC_LIMIT = 120


def tool_index(tools: list[ToolRow]) -> list[dict[str, str]]:
    """Return compressed index rows for routing input.

    Each row: {id: fullname, d: truncated description}.
    Schemas are excluded to keep routing context-light.
    """
    return [
        {
            "id": f"{row.server}:{row.name}",
            "d": (row.desc or "")[:_DESC_LIMIT],
        }
        for row in tools
    ]


def tool_subset(all_tools: list[ToolRow], picked: set[str]) -> list[ToolRow]:
    """Return only tools whose fullname is in picked set.

    fullname = "{server}:{name}"; single injection seam (spec C3B.4.a).
    """
    return [t for t in all_tools if f"{t.server}:{t.name}" in picked]
