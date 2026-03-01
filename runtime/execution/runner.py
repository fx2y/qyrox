"""Unified PlanIR runner: topological node dispatcher with typed events.

run_plan: walks plan.nodes in topo order, dispatches per NodeKind, emits NodeEvent.
dispatch_node: pure dispatch table; one branch per NodeKind (model/code/tool/reduce/artifact).
NodeKind handlers are injected via Runner protocol — no executor leakage into runner.

Design:
- Stable topo ordering: topo_sort (Kahn's + lexicographic tie-break) from execution/plan.py.
- NodeEvent emitted at started/finished/failed for each node via append_event callback.
- Replay mode: freeze oracle wraps each dispatch via maybe_frozen.
"""

from __future__ import annotations

from typing import Any, Protocol

from contracts.codec import pack_contract
from contracts.events import NODE_EVENT_ID, NODE_EVENT_V, NodeEvent
from contracts.execution import ExecCtx
from contracts.plan_ir import NodeKind, NodeRef, PlanIR, PlanNode
from runtime.execution.freeze import call_key, maybe_frozen
from runtime.execution.plan import topo_sort


class NodeRunner(Protocol):
    """Per-kind node execution handler injected into run_plan."""

    async def run_node(
        self,
        node: PlanNode,
        inputs: dict[str, NodeRef],
        ctx: ExecCtx,
    ) -> NodeRef | dict[str, object]:
        """Execute one node; return NodeRef on success or error dict on failure."""
        ...


async def run_plan(
    plan: PlanIR,
    runner: NodeRunner,
    ctx: ExecCtx,
    *,
    append_event: Any = None,  # async (node_event_dict) -> None; optional
    freeze_store: Any = None,  # IoFreezeStore-compatible; required in frozen mode
) -> dict[str, NodeRef | dict[str, object]]:
    """Execute PlanIR nodes in stable topo order; emit typed NodeEvents.

    Returns mapping node_id → NodeRef (success) or error dict (failure).
    Events: started + finished|failed for each node, appended via append_event.
    Freeze mode: each node dispatch wrapped by maybe_frozen oracle.
    """
    ordered = topo_sort(plan.nodes)
    outputs: dict[str, NodeRef | dict[str, object]] = {}

    for node in ordered:
        inputs = {dep: outputs[dep] for dep in node.deps if dep in outputs}  # type: ignore[misc]

        await _emit_node_event(append_event, plan.run_id, node.id, "started", inputs)

        key = call_key(f"node.{node.kind}", {"node_id": node.id, "deps": list(node.deps)})

        async def _live(n: PlanNode = node, inp: dict = inputs) -> NodeRef | dict[str, object]:
            return await runner.run_node(n, inp, ctx)

        if ctx.freeze_mode and freeze_store is not None:
            result = await maybe_frozen(
                "frozen" if ctx.freeze_mode else "live",
                key,
                freeze_store,
                _live,
            )
        else:
            result = await _live()

        outputs[node.id] = result  # type: ignore[assignment]

        if isinstance(result, dict) and result.get("kind") in (
            "validation",
            "model",
            "db",
            "unknown",
        ):
            await _emit_node_event(append_event, plan.run_id, node.id, "failed", result)
        else:
            out_ref = result if isinstance(result, NodeRef) else None
            await _emit_node_event(
                append_event, plan.run_id, node.id, "finished", out_ref
            )

    return outputs


async def _emit_node_event(
    append_event: Any,
    run_id: str,
    node_id: str,
    state: str,
    payload: Any,
) -> None:
    """Emit typed NodeEvent via append_event callback; no-op if callback is None."""
    if append_event is None:
        return
    ev = NodeEvent(
        node_id=node_id,
        state=state,  # type: ignore[arg-type]
        in_ref=None,
        out_ref=None,
    )
    try:
        await append_event(NODE_EVENT_ID, NODE_EVENT_V, pack_contract(ev))
    except Exception:
        pass  # event emission is best-effort; never breaks plan execution
