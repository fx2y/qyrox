"""Executor selector: deterministic Monty-default, PTC-fallback routing.

Policy: Monty is default for code without imports/heavy compute.
PTC is selected when code requires imports (detected via AST).
Fallback preserves ledger continuity: same node ids, same contract envelopes.
"""

from __future__ import annotations

import ast
from typing import Any, Literal

from contracts.codec import parse_contract
from contracts.execution import CodePlan, ExecCtx, ExecResult
from contracts.plan_ir import PlanIR


def needs_ptc(code: str) -> bool:
    """Return True if code contains import statements (must use PTC fallback).

    Deterministic: same code → same decision. AST-based, not heuristic.
    """
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return False  # syntax errors handled by executor
    return any(isinstance(n, (ast.Import, ast.ImportFrom)) for n in ast.walk(tree))


def route(plan: PlanIR) -> Literal["monty", "ptc"]:
    """Deterministic executor selection for a PlanIR.

    Returns 'ptc' if any CODE node contains import statements; else 'monty'.
    Single pass over plan nodes; no side effects.
    """
    for node in plan.nodes:
        if node.kind != "code":
            continue
        code_plan = parse_contract(CodePlan, node.payload)
        if needs_ptc(code_plan.code):
            return "ptc"
    return "monty"


class ExecutorSelector:
    """Route-and-execute: selects Monty or PTC, delegates to appropriate executor.

    monty: MontyExecutor instance.
    ptc: PTCExecutor instance.
    Both must implement the Executor protocol.
    """

    def __init__(self, monty: Any, ptc: Any) -> None:
        self._monty = monty
        self._ptc = ptc

    async def execute(self, plan: PlanIR, ctx: ExecCtx) -> ExecResult:
        """Route plan to Monty or PTC, execute, return typed result.

        Selection is deterministic: same plan → same executor. No fallback at runtime
        (fallback happens at selector level before execution starts).
        """
        backend = route(plan)
        if backend == "ptc":
            return await self._ptc.execute(plan, ctx)
        return await self._monty.execute(plan, ctx)
