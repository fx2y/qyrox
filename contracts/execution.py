"""Execution contracts: context, result, budget policy, and session state.

ExecCtx/ExecResult are the typed seam between runtime planner and infra executor.
Budget/BudgetExceeded enforce fail-closed policy at model/node/tool boundaries.
CodePlan + ExecSession are PTC-specific; reused by PTC runner and checkpoint store.
"""

from __future__ import annotations

from typing import Literal

from contracts.base import ContractModel
from contracts.errors import Blame, Err, Kind

EXEC_CTX_ID = "exec_ctx"
EXEC_CTX_V = 1

EXEC_RESULT_ID = "exec_result"
EXEC_RESULT_V = 1

BUDGET_ID = "budget"
BUDGET_V = 1

CODE_PLAN_ID = "code_plan"
CODE_PLAN_V = 1

EXEC_SESSION_ID = "exec_session"
EXEC_SESSION_V = 1

# DBOS workflow preamble before first dispatchable PlanIR node.
PLAN_NODE_BASE_STEP = 2  # step0=normalize, step1=model_call


class Budget(ContractModel):
    """Hard caps enforced at every loop/node/tool boundary. Fail-closed on any breach."""

    tokens: int = 0
    steps: int = 0
    tool_calls: int = 0
    bytes: int = 0
    depth: int = 0
    subcalls: int = 0  # C5: max RLM subcall iterations


class BudgetExceeded(ContractModel):
    """Typed budget breach envelope. Replaces ad-hoc string messages at every seam."""

    kind: Literal["tokens", "steps", "tool_calls", "bytes", "depth", "subcalls"]
    limit: int
    used: int
    where: str  # dotted location: e.g. 'node.model', 'ptc.tool_bridge'

    def as_err(self) -> Err:
        return Err(
            kind=Kind.VALIDATION,
            retryable=False,
            blame=Blame.USER,
            msg=f"budget.{self.kind} exceeded: used={self.used} limit={self.limit} at {self.where}",
            data={"kind": self.kind, "limit": self.limit, "used": self.used, "where": self.where},
        )


class Usage(ContractModel):
    """Accumulated usage counters for one execution span."""

    tokens_in: int = 0
    tokens_out: int = 0
    tool_calls: int = 0
    tool_bytes: int = 0
    steps: int = 0
    depth: int = 0
    subcalls: int = 0  # C5: RLM subcall count


class ExecCtx(ContractModel):
    """Execution context passed to Executor.execute().

    freeze_mode: if True, io_freeze is the oracle (no live calls).
    budget: hard caps; executor checks before each node/tool.
    """

    run_id: str
    freeze_mode: bool = False
    budget: Budget = Budget()


class ExecResult(ContractModel):
    """Result of executing one PlanIR: per-node output refs + usage + optional error."""

    run_id: str
    node_outputs: dict[str, object]  # node_id -> packed NodeRef or Err
    usage: Usage = Usage()
    err: Err | None = None


class CodePlan(ContractModel):
    """Typed code execution plan for PTC runner.

    code: Python source to execute inside the sandbox.
    expected_artifacts: artifact URIs the plan must produce (checked post-exec).
    """

    language: Literal["python"] = "python"
    code: str
    expected_artifacts: tuple[str, ...] = ()


class ExecSession(ContractModel):
    """PTC container/session state persisted as checkpoint metadata.

    checkpoint: index of last successfully committed code chunk.
    container_id: live container handle (None before first chunk).
    """

    run_id: str
    container_id: str | None = None
    checkpoint: int = 0


EVAL_METRIC_ID = "eval_metric"
EVAL_METRIC_V = 1


class EvalMetric(ContractModel):
    """C5D.2: machine-readable eval gate result for RLM benchmark suite.

    case_id: fixture label (e.g. "bigdoc", "multidoc", "needle").
    schema_ok: True iff map+reduce contracts pass validation.
    tool_calls: total subcall count (map calls + 1 reduce).
    cost_usd: estimated cost in USD (0.0 in tests; real in prod).
    replay_identical: True iff pack_contract output is byte-identical on second run.
    """

    case_id: str
    schema_ok: bool
    tool_calls: int
    cost_usd: float = 0.0
    replay_identical: bool = False
