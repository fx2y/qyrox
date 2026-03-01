"""contracts - versioned Pydantic contracts. Pure; no side-effects."""

# Expose new C4 contract families for convenience imports.
from contracts.execution import (  # noqa: F401
    Budget,
    BudgetExceeded,
    CodePlan,
    ExecCtx,
    ExecResult,
    ExecSession,
    Usage,
)
from contracts.plan_ir import PlanIR, PlanNode, node_id  # noqa: F401
