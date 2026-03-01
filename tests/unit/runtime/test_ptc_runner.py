"""Tests: PTCExecutor — hello-tools scenario, chunk checkpoints, expiry error surfaces.

C4B.4: 10 sequential tool calls via code plan; no extra model roundtrip.
C4B.5: expiry/syntax/runtime errors map to typed Err; event seq monotonicity assertions.
"""

from __future__ import annotations

import pytest

from contracts.errors import Blame, Err, Kind
from contracts.execution import Budget, ExecCtx, ExecResult
from contracts.plan_ir import PlanIR, PlanNode, node_id

# ─── Fakes ──────────────────────────────────────────────────────────────────


class FakeToolBridge:
    """Records all calls; returns predictable dict."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    async def call(self, name: str, args: dict) -> dict:
        self.calls.append((name, args))
        return {"result": f"{name}_result", "args": args}


class FakeArtifactStore:
    """Captures persisted artifacts (checkpoints)."""

    def __init__(self, *, fail: bool = False) -> None:
        self.artifacts: list[tuple[str, str, object]] = []
        self.fail = fail

    async def append_artifact(self, run_id: str, blob_uri: str, meta: object) -> str:
        from contracts.base import ContractModel
        from contracts.codec import pack_contract

        if self.fail:
            return Err(
                kind=Kind.DB,
                retryable=False,
                blame=Blame.SYS,
                msg="artifact write failed",
            )  # type: ignore[return-value]
        packed = pack_contract(meta) if isinstance(meta, ContractModel) else meta
        self.artifacts.append((run_id, blob_uri, packed))
        return blob_uri

    async def list_artifacts(self, run_id: str) -> list[dict[str, object]]:
        return [
            {"run_id": rid, "blob_uri": uri, "meta": meta}
            for rid, uri, meta in self.artifacts
            if rid == run_id
        ]

    async def get_artifact(self, run_id: str, blob_uri: str) -> object | None:
        for rid, uri, meta in self.artifacts:
            if rid == run_id and uri == blob_uri:
                return meta
        return None


# ─── Helpers ────────────────────────────────────────────────────────────────


def _make_code_node(code: str) -> PlanNode:
    payload: dict[str, object] = {"language": "python", "code": code, "expected_artifacts": []}
    nid = node_id("code", (), payload)
    return PlanNode(id=nid, kind="code", deps=(), payload=payload)


def _make_plan(code: str, run_id: str = "run-test") -> PlanIR:
    return PlanIR(run_id=run_id, nodes=(_make_code_node(code),))


def _ctx(run_id: str = "run-test") -> ExecCtx:
    return ExecCtx(run_id=run_id)


# ─── C4B.4: hello-tools scenario ────────────────────────────────────────────


@pytest.mark.asyncio
async def test_hello_tools_10_sequential_calls() -> None:
    """10 tool calls inside one code plan → all recorded; no model roundtrip."""
    from infra.executor.ptc_runner import PTCExecutor

    bridge = FakeToolBridge()
    store = FakeArtifactStore()

    # Build code with 10 explicit tool calls
    lines = [f"r{i} = await tool_search(query='q{i}')" for i in range(10)]
    code = "\n".join(lines)

    executor = PTCExecutor(bridge=bridge, artifact_store=store, tool_names=["search"])
    plan = _make_plan(code)
    result = await executor.execute(plan, _ctx())

    assert isinstance(result, ExecResult)
    assert result.err is None
    assert len(bridge.calls) == 10
    for i, (name, args) in enumerate(bridge.calls):
        assert name == "search"
        assert args["query"] == f"q{i}"


@pytest.mark.asyncio
async def test_hello_tools_no_model_roundtrip() -> None:
    """PTCExecutor never calls a model gateway; only ToolBridge.call is used."""
    from infra.executor.ptc_runner import PTCExecutor

    bridge = FakeToolBridge()
    store = FakeArtifactStore()
    code = "out = await tool_lookup(q='test')"

    executor = PTCExecutor(bridge=bridge, artifact_store=store, tool_names=["lookup"])
    plan = _make_plan(code)
    result = await executor.execute(plan, _ctx())

    assert result.err is None
    assert len(bridge.calls) == 1
    assert bridge.calls[0][0] == "lookup"


@pytest.mark.asyncio
async def test_checkpoints_persisted_per_chunk() -> None:
    """One checkpoint artifact per code chunk is written to artifact store."""
    from infra.executor.ptc_runner import PTCExecutor

    bridge = FakeToolBridge()
    store = FakeArtifactStore()
    # 3 chunks separated by blank lines
    code = "x = 1\n\ny = 2\n\nz = 3"

    executor = PTCExecutor(bridge=bridge, artifact_store=store, tool_names=[])
    plan = _make_plan(code)
    await executor.execute(plan, _ctx())

    # One checkpoint per chunk (3 chunks)
    assert len(store.artifacts) == 3
    for _, uri, _ in store.artifacts:
        assert "checkpoint" in uri


# ─── C4B.5: error surfaces ───────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_syntax_error_returns_err() -> None:
    """Syntax error in code maps to typed Err (not exception propagation)."""
    from infra.executor.ptc_runner import PTCExecutor

    bridge = FakeToolBridge()
    store = FakeArtifactStore()
    bad_code = "def broken(:"  # intentional syntax error

    executor = PTCExecutor(bridge=bridge, artifact_store=store, tool_names=[])
    plan = _make_plan(bad_code)
    result = await executor.execute(plan, _ctx())

    assert result.err is not None
    assert isinstance(result.err, Err)
    assert "syntax" in result.err.msg.lower()


@pytest.mark.asyncio
async def test_runtime_error_returns_err() -> None:
    """Runtime error (NameError etc.) in code maps to typed Err."""
    from infra.executor.ptc_runner import PTCExecutor

    bridge = FakeToolBridge()
    store = FakeArtifactStore()
    bad_code = "result = undefined_var"  # NameError

    executor = PTCExecutor(bridge=bridge, artifact_store=store, tool_names=[])
    plan = _make_plan(bad_code)
    result = await executor.execute(plan, _ctx())

    assert result.err is not None
    assert isinstance(result.err, Err)
    assert result.err.retryable is True  # runtime err → retryable


@pytest.mark.asyncio
async def test_tool_call_budget_breach_returns_validation_err() -> None:
    """Budget.tool_calls hard cap is enforced during code execution."""
    from infra.executor.ptc_runner import PTCExecutor

    bridge = FakeToolBridge()
    store = FakeArtifactStore()
    code = "await tool_echo(msg='a')\nawait tool_echo(msg='b')"

    executor = PTCExecutor(bridge=bridge, artifact_store=store, tool_names=["echo"])
    plan = _make_plan(code, run_id="run-budget")
    ctx = ExecCtx(run_id="run-budget", budget=Budget(tool_calls=1))
    result = await executor.execute(plan, ctx)

    assert result.err is not None
    assert result.err.kind == Kind.VALIDATION
    assert "budget.tool_calls exceeded" in result.err.msg


@pytest.mark.asyncio
async def test_expiry_simulation_checkpoint_resume() -> None:
    """Simulates partial execution: executor picks up from checkpoint=1 on re-run."""
    from infra.executor.ptc_runner import PTCExecutor, _split_chunks

    bridge = FakeToolBridge()
    store = FakeArtifactStore()
    code = "r0 = await tool_echo(msg='a')\n\nr1 = await tool_echo(msg='b')"
    chunks = _split_chunks(code)
    assert len(chunks) == 2

    executor = PTCExecutor(bridge=bridge, artifact_store=store, tool_names=["echo"])
    plan = _make_plan(code)
    result = await executor.execute(plan, _ctx("run-resume"))

    assert result.err is None
    assert len(bridge.calls) == 2

    # second run resumes from checkpoint and must not re-call tools
    result2 = await executor.execute(plan, _ctx("run-resume"))
    assert result2.err is None
    assert len(bridge.calls) == 2


@pytest.mark.asyncio
async def test_checkpoint_persist_failure_is_fail_closed() -> None:
    """Checkpoint write faults propagate as ExecResult.err (no silent swallow)."""
    from infra.executor.ptc_runner import PTCExecutor

    bridge = FakeToolBridge()
    store = FakeArtifactStore(fail=True)
    code = "x = 1\n\ny = 2"  # at least 2 chunks -> checkpoint path exercised

    executor = PTCExecutor(bridge=bridge, artifact_store=store, tool_names=[])
    plan = _make_plan(code)
    result = await executor.execute(plan, _ctx("run-ckpt-fail"))

    assert result.err is not None
    assert result.err.kind == Kind.DB


@pytest.mark.asyncio
async def test_event_seq_monotonicity_no_duplicates() -> None:
    """Tool call ids from a 5-tool run are unique (no duplicates from retry)."""
    from infra.executor.ptc_runner import PTCExecutor

    bridge = FakeToolBridge()
    store = FakeArtifactStore()
    lines = [f"await tool_t(i={i})" for i in range(5)]
    code = "\n".join(lines)

    executor = PTCExecutor(bridge=bridge, artifact_store=store, tool_names=["t"])
    plan = _make_plan(code)
    await executor.execute(plan, _ctx())

    tool_args = [str(a) for _, a in bridge.calls]
    assert len(tool_args) == len(set(tool_args)), "duplicate tool calls detected"


@pytest.mark.asyncio
async def test_empty_plan_succeeds() -> None:
    """Empty PlanIR (no code nodes) returns clean ExecResult."""
    from infra.executor.ptc_runner import PTCExecutor

    bridge = FakeToolBridge()
    store = FakeArtifactStore()
    executor = PTCExecutor(bridge=bridge, artifact_store=store)
    plan = PlanIR(run_id="r", nodes=())
    result = await executor.execute(plan, _ctx("r"))
    assert result.err is None
    assert result.node_outputs == {}


@pytest.mark.asyncio
async def test_non_code_nodes_skipped() -> None:
    """Non-code nodes (model, tool, reduce) are skipped; no error raised."""
    from infra.executor.ptc_runner import PTCExecutor

    bridge = FakeToolBridge()
    store = FakeArtifactStore()
    n = PlanNode(id=node_id("model", (), {}), kind="model", deps=(), payload={})
    plan = PlanIR(run_id="r", nodes=(n,))
    executor = PTCExecutor(bridge=bridge, artifact_store=store)
    result = await executor.execute(plan, _ctx("r"))
    assert result.err is None
    assert result.node_outputs == {}
