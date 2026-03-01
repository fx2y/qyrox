"""PlanIR contracts: typed DAG for durable plan execution.

NodeKind discriminates execution semantics; NodeRef is the immutable pointer
to an artifact/result produced by a node; PlanNode + PlanIR form the frozen DAG.
All ids are deterministic blake2b hashes; no random UUIDs in the plan graph.
"""

from __future__ import annotations

import hashlib
from typing import Literal

import orjson

from contracts.base import ContractModel

PLAN_IR_ID = "plan_ir"
PLAN_IR_V = 1

NODE_REF_ID = "node_ref"
NODE_REF_V = 1

NodeKind = Literal["model", "code", "tool", "reduce", "artifact"]


class NodeRef(ContractModel):
    """Immutable pointer to a node output: blob_uri + schema_id for typed retrieval."""

    node_id: str
    schema_id: str
    blob_uri: str


class PlanNode(ContractModel):
    """Single node in the execution DAG.

    id: deterministic hash from (kind, deps, payload) via node_id().
    deps: upstream node ids (topological ordering inputs).
    payload: typed dict describing what to execute; schema governed by kind.
    """

    id: str
    kind: NodeKind
    deps: tuple[str, ...] = ()
    payload: dict[str, object]


class PlanIR(ContractModel):
    """Frozen, versioned execution DAG.

    run_id: owner run for traceability.
    nodes: ordered (topo-stable) sequence; executor walks in order.
    """

    run_id: str
    nodes: tuple[PlanNode, ...]


def node_id(kind: str, deps: tuple[str, ...], payload: dict[str, object]) -> str:
    """Stable deterministic id: blake2b-16 of [kind, sorted deps, sorted payload]."""
    b = orjson.dumps([kind, list(deps), payload], option=orjson.OPT_SORT_KEYS)
    return hashlib.blake2b(b, digest_size=16).hexdigest()
