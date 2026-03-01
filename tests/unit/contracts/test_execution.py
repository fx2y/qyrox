"""Tests: execution contracts — ExecCtx, ExecResult, Budget, BudgetExceeded, CodePlan, ExecSession."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from contracts.codec import pack_contract, parse_contract
from contracts.errors import Err
from contracts.execution import (
    Budget,
    BudgetExceeded,
    CodePlan,
    ExecCtx,
    ExecResult,
    ExecSession,
    Usage,
)


class TestBudget:
    def test_defaults_zero(self) -> None:
        b = Budget()
        assert b.tokens == 0
        assert b.depth == 0

    def test_roundtrip(self) -> None:
        b = Budget(tokens=1000, steps=10, tool_calls=5, bytes=512, depth=3)
        b2 = parse_contract(Budget, pack_contract(b))
        assert b2 == b


class TestBudgetExceeded:
    def test_as_err(self) -> None:
        be = BudgetExceeded(kind="tokens", limit=100, used=200, where="node.model")
        err = be.as_err()
        assert isinstance(err, Err)
        assert "tokens" in err.msg
        assert err.retryable is False

    def test_roundtrip(self) -> None:
        be = BudgetExceeded(kind="depth", limit=5, used=6, where="rlm.subcall")
        be2 = parse_contract(BudgetExceeded, pack_contract(be))
        assert be2 == be


class TestExecCtx:
    def test_defaults(self) -> None:
        ctx = ExecCtx(run_id="r1")
        assert ctx.freeze_mode is False
        assert isinstance(ctx.budget, Budget)

    def test_roundtrip(self) -> None:
        ctx = ExecCtx(run_id="r2", freeze_mode=True, budget=Budget(tokens=500))
        ctx2 = parse_contract(ExecCtx, pack_contract(ctx))
        assert ctx2 == ctx

    def test_extra_field_rejected(self) -> None:
        with pytest.raises(ValidationError):
            ExecCtx(run_id="r1", unknown_field="bad")  # type: ignore[call-arg]


class TestExecResult:
    def test_minimal(self) -> None:
        r = ExecResult(run_id="r1", node_outputs={})
        assert r.err is None
        assert isinstance(r.usage, Usage)

    def test_roundtrip(self) -> None:
        r = ExecResult(run_id="r1", node_outputs={"nid": {"blob_uri": "s3://x"}})
        r2 = parse_contract(ExecResult, pack_contract(r))
        assert r2 == r


class TestCodePlan:
    def test_defaults(self) -> None:
        cp = CodePlan(code="print('hi')")
        assert cp.language == "python"
        assert cp.expected_artifacts == ()

    def test_roundtrip(self) -> None:
        cp = CodePlan(code="x=1", expected_artifacts=("s3://a", "s3://b"))
        cp2 = parse_contract(CodePlan, pack_contract(cp))
        assert cp2 == cp


class TestExecSession:
    def test_defaults(self) -> None:
        s = ExecSession(run_id="r1")
        assert s.container_id is None
        assert s.checkpoint == 0

    def test_roundtrip(self) -> None:
        s = ExecSession(run_id="r1", container_id="ctr-abc", checkpoint=3)
        s2 = parse_contract(ExecSession, pack_contract(s))
        assert s2 == s
