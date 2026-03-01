"""Pure deterministic planner: normalize + build_plan with topo sort. No I/O; testable standalone.

build_plan: RunInput → PlanIR (single model node for now; extended in C4B/C4D).
topo_sort: Kahn's algorithm; deterministic order for equal-depth nodes (stable sort by id).
"""

from __future__ import annotations

from collections import defaultdict, deque

from contracts.agent import RunInput
from contracts.plan_ir import PlanIR, PlanNode, node_id
from runtime.steps.normalize import normalize_input


def topo_sort(nodes: tuple[PlanNode, ...]) -> list[PlanNode]:
    """Kahn topological sort. Deterministic: ties broken by node id (lexicographic).

    Raises ValueError on cycle detection.
    """
    index: dict[str, PlanNode] = {n.id: n for n in nodes}
    in_degree: dict[str, int] = {n.id: 0 for n in nodes}
    rev_edges: dict[str, list[str]] = defaultdict(list)

    for n in nodes:
        for dep in n.deps:
            in_degree[n.id] += 1
            rev_edges[dep].append(n.id)

    # seed with zero-in-degree nodes, sorted for determinism
    queue: deque[str] = deque(sorted(nid for nid, deg in in_degree.items() if deg == 0))
    result: list[PlanNode] = []

    while queue:
        nid = queue.popleft()
        result.append(index[nid])
        for child in sorted(rev_edges[nid]):  # sorted for determinism
            in_degree[child] -= 1
            if in_degree[child] == 0:
                queue.append(child)

    if len(result) != len(nodes):
        raise ValueError("cycle detected in PlanIR DAG")

    return result


def build_plan(inp: RunInput) -> PlanIR:
    """Build a deterministic PlanIR from a RunInput.

    Current implementation: single MODEL node (seed for C4B/C4D extension).
    Node id is stable: same input always produces same id.
    """
    normalized = normalize_input(inp)
    payload: dict[str, object] = {"user_text": normalized.user_text}
    nid = node_id("model", (), payload)
    node = PlanNode(id=nid, kind="model", deps=(), payload=payload)
    return PlanIR(run_id=inp.run_id, nodes=(node,))
