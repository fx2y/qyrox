"""Tests: upcast registry and chain migration."""

import pytest

from contracts.upcast import register_upcast, upcast


def _v1_to_v2(d: dict) -> dict:  # type: ignore[type-arg]
    return {**d, "new_field": "added"}


def test_register_and_upcast_single_step() -> None:
    cid = "test.upcast.single"
    register_upcast(cid, 1, 2, _v1_to_v2)
    result = upcast(cid, {"old": "data"}, from_v=1, to_v=2)
    assert result["new_field"] == "added"
    assert result["old"] == "data"


def test_upcast_identity() -> None:
    cid = "test.upcast.identity"
    payload = {"x": 1}
    result = upcast(cid, payload, from_v=3, to_v=3)
    assert result == payload


def test_upcast_chain() -> None:
    cid = "test.upcast.chain"
    register_upcast(cid, 1, 2, lambda d: {**d, "v2": True})
    register_upcast(cid, 2, 3, lambda d: {**d, "v3": True})
    result = upcast(cid, {"orig": 1}, from_v=1, to_v=3)
    assert result["v2"] is True
    assert result["v3"] is True


def test_upcast_missing_raises() -> None:
    cid = "test.upcast.missing"
    with pytest.raises(KeyError, match="No upcaster"):
        upcast(cid, {}, from_v=5, to_v=6)


def test_register_non_sequential_raises() -> None:
    cid = "test.upcast.nonseq"
    with pytest.raises(ValueError, match="sequential"):
        register_upcast(cid, 1, 3, lambda d: d)


# C4A.2.c: scaffold upcast stubs for new C4 contract families
def test_plan_ir_v1_identity() -> None:
    """PlanIR v1 identity: roundtrip with no migration needed."""
    from contracts.plan_ir import PLAN_IR_ID, PLAN_IR_V

    payload = {"run_id": "r1", "nodes": []}
    result = upcast(payload=payload, contract_id=PLAN_IR_ID, from_v=PLAN_IR_V, to_v=PLAN_IR_V)
    assert result == payload


def test_exec_ctx_v1_identity() -> None:
    """ExecCtx v1 identity: no migration needed yet."""
    from contracts.execution import EXEC_CTX_ID, EXEC_CTX_V

    payload = {"run_id": "r1", "freeze_mode": False, "budget": {}}
    result = upcast(payload=payload, contract_id=EXEC_CTX_ID, from_v=EXEC_CTX_V, to_v=EXEC_CTX_V)
    assert result == payload
