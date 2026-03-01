"""Executor and ToolBridge runtime ports: narrow protocols for code execution seams.

Runtime usecases depend on these protocols; infra adapters implement them.
PTC adapter: infra/executor/ptc_runner.py; Monty adapter: infra/executor/monty_runner.py (C4C).
No DBOS / session / model SDK types leak through these seams.
"""

from __future__ import annotations

from typing import Protocol

from contracts.execution import ExecCtx, ExecResult
from contracts.plan_ir import PlanIR


class ToolBridge(Protocol):
    """Narrow tool invocation seam: validate args then call backing MCP/infra invoker.

    All validation (schema + budget) happens inside the implementation.
    Callers never see raw MCP content unions.
    """

    async def call(self, name: str, args: dict[str, object]) -> dict[str, object]:
        """Invoke named tool; raise ToolErr on failure (never raw exceptions).

        args must conform to the tool's registered JSON schema.
        """
        ...


class Executor(Protocol):
    """Single entry: execute a frozen PlanIR inside a typed ExecCtx.

    Implementations: PTCExecutor (infra/executor/ptc_runner.py),
    MontyExecutor (infra/executor/monty_runner.py, C4C).
    Both swap without touching runtime usecases.
    """

    async def execute(self, plan: PlanIR, ctx: ExecCtx) -> ExecResult:
        """Execute plan nodes in topo order; return typed result or err inside ExecResult."""
        ...
