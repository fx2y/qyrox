"""Tests: PlanIR contracts — node_id stability, topo sort, roundtrip codec."""

from __future__ import annotations

import pytest

from contracts.codec import pack_contract, parse_contract
from contracts.plan_ir import PLAN_IR_ID, PlanIR, PlanNode, node_id
from runtime.execution.plan import build_plan, topo_sort


class TestNodeId:
    def test_stable_same_input(self) -> None:
        nid1 = node_id("model", (), {"text": "hi"})
        nid2 = node_id("model", (), {"text": "hi"})
        assert nid1 == nid2

    def test_different_kind(self) -> None:
        assert node_id("model", (), {}) != node_id("code", (), {})

    def test_different_payload(self) -> None:
        assert node_id("tool", (), {"a": 1}) != node_id("tool", (), {"a": 2})

    def test_deps_order_stable(self) -> None:
        # deps are a tuple; same set in same order → same id
        nid1 = node_id("reduce", ("a", "b"), {})
        nid2 = node_id("reduce", ("a", "b"), {})
        assert nid1 == nid2

    def test_hex_16_bytes(self) -> None:
        nid = node_id("artifact", (), {"x": "y"})
        assert len(nid) == 32  # blake2b digest_size=16 → 32 hex chars


class TestTopoSort:
    def _node(self, kind: str, deps: tuple[str, ...], payload: dict) -> PlanNode:
        return PlanNode(
            id=node_id(kind, deps, payload),
            kind=kind,  # type: ignore[arg-type]
            deps=deps,
            payload=payload,
        )

    def test_single_node(self) -> None:
        n = self._node("model", (), {})
        result = topo_sort((n,))
        assert result == [n]

    def test_linear_chain(self) -> None:
        n1 = self._node("model", (), {"i": 0})
        n2 = PlanNode(
            id=node_id("code", (n1.id,), {"i": 1}), kind="code", deps=(n1.id,), payload={"i": 1}
        )
        result = topo_sort((n2, n1))  # reversed input order
        assert result == [n1, n2]

    def test_diamond(self) -> None:
        root = self._node("model", (), {})
        left = PlanNode(
            id=node_id("tool", (root.id,), {"s": "L"}),
            kind="tool",
            deps=(root.id,),
            payload={"s": "L"},
        )
        right = PlanNode(
            id=node_id("tool", (root.id,), {"s": "R"}),
            kind="tool",
            deps=(root.id,),
            payload={"s": "R"},
        )
        sink = PlanNode(
            id=node_id("reduce", (left.id, right.id), {}),
            kind="reduce",
            deps=(left.id, right.id),
            payload={},
        )
        result = topo_sort((root, left, right, sink))
        assert result[0] == root
        assert result[-1] == sink

    def test_cycle_raises(self) -> None:
        nid_a = "aaaa" * 8
        nid_b = "bbbb" * 8
        a = PlanNode(id=nid_a, kind="model", deps=(nid_b,), payload={})
        b = PlanNode(id=nid_b, kind="model", deps=(nid_a,), payload={})
        with pytest.raises(ValueError, match="cycle"):
            topo_sort((a, b))

    def test_deterministic_order_same_input(self) -> None:
        nodes = tuple(
            PlanNode(id=node_id("tool", (), {"i": i}), kind="tool", deps=(), payload={"i": i})
            for i in range(5)
        )
        r1 = topo_sort(nodes)
        r2 = topo_sort(nodes[::-1])
        assert [n.id for n in r1] == [n.id for n in r2]


class TestPlanIRRoundtrip:
    def test_roundtrip_empty_nodes(self) -> None:
        plan = PlanIR(run_id="r1", nodes=())
        packed = pack_contract(plan)
        plan2 = parse_contract(PlanIR, packed)
        assert plan2 == plan

    def test_roundtrip_with_node(self) -> None:
        nid = node_id("model", (), {"q": "hello"})
        n = PlanNode(id=nid, kind="model", deps=(), payload={"q": "hello"})
        plan = PlanIR(run_id="abc", nodes=(n,))
        packed = pack_contract(plan)
        plan2 = parse_contract(PlanIR, packed)
        assert plan2.nodes[0].id == nid
        assert plan2.run_id == "abc"

    def test_schema_id_constant(self) -> None:
        assert PLAN_IR_ID == "plan_ir"


class TestBuildPlan:
    def test_returns_plan_ir(self) -> None:
        from contracts.agent import RunInput
        from contracts.base import ContractMeta

        inp = RunInput(meta=ContractMeta(id="agent", v=1), run_id="r1", user_text="hello")
        plan = build_plan(inp)
        assert isinstance(plan, PlanIR)
        assert len(plan.nodes) == 1
        assert plan.nodes[0].kind == "model"

    def test_stable_for_same_input(self) -> None:
        from contracts.agent import RunInput
        from contracts.base import ContractMeta

        inp = RunInput(meta=ContractMeta(id="agent", v=1), run_id="r1", user_text="stable test")
        p1 = build_plan(inp)
        p2 = build_plan(inp)
        assert p1.nodes[0].id == p2.nodes[0].id
