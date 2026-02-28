"""Toolset contracts: active vs dormant tool exposure budgets."""

from contracts.base import ContractModel
from contracts.tool_registry import ToolRow

TOOLSET_ID = "toolset"
TOOLSET_V = 1


class ActiveToolset(ContractModel):
    """The subset of tools injected into the current agent context.

    Budget: C3B caps active tools at 20. All items must pass allowlist check.
    tools: ordered list; earlier tools are higher priority for injection.
    """

    run_id: str
    tools: list[ToolRow]
    budget: int = 20


class DormantToolset(ContractModel):
    """Full registry snapshot for a run (not yet injected).

    Held by the router to enable progressive disclosure: inject active slice,
    keep dormant slice available for lazy promotion.
    """

    run_id: str
    tools: list[ToolRow]
