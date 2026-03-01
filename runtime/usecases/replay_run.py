"""replay_run usecase: trigger a durable replay/fork via DurableRunner.

Supports:
- from_step: DBOS step index (existing; maps to workflow checkpoint).
- from_node: PlanIR node index (C4D.3); mapped to nearest DBOS step via node-to-step index.
"""

from __future__ import annotations

from contracts.agent import RunOutput
from contracts.api import ReplayMode
from contracts.errors import Err
from contracts.execution import PLAN_NODE_BASE_STEP
from runtime.ports.durable import DurableRunner


async def replay_run(
    run_id: str,
    from_step: int,
    mode: ReplayMode,
    *,
    durable_runner: DurableRunner,
    from_node: int | None = None,
) -> RunOutput | Err:
    """Replay run from step N (or node N) in live/freeze mode via durable runner.

    from_node: if provided, maps node index to DBOS step via _node_to_step().
    from_step: used directly when from_node is None.
    Preserves prior checkpoints; recomputes downstream only.
    """
    if from_node is not None:
        from_step = _node_to_step(from_node)
    return await durable_runner.replay(run_id, from_step, mode)


def _node_to_step(node_idx: int) -> int:
    """Map PlanIR node index to DBOS step index.

    Mapping policy (C4D.3): normalize (step 0) + model_call (step 1) are fixed.
    Node 0 → step 2 (first dispatchable node after normalize+model_call preamble).
    Each subsequent node adds 1 step.
    """
    if node_idx < 0:
        raise ValueError(f"from_node must be >= 0; got {node_idx}")
    return node_idx + PLAN_NODE_BASE_STEP
