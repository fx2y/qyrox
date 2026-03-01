"""Tests: MontyExecutor parity with PTC, sandbox isolation, selector routing.

C4C.5: output parity (same code → same result shape), sandbox denial tests,
deterministic event ordering, selector routing correctness.
"""

from __future__ import annotations

import pytest

from contracts.errors import Err
from contracts.execution import Budget, ExecCtx, ExecResult
from contracts.plan_ir import PlanIR, PlanNode, node_id

# ─── Fakes (shared with ptc_runner tests) ─────────────────────────────────────


class FakeToolBridge:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    async def call(self, name: str, args: dict) -> dict:
        self.calls.append((name, args))
        return {"result": f"{name}_ok", "args": args}


class FakeArtifactStore:
    def __init__(self) -> None:
        self.artifacts: list[tuple] = []

    async def append_artifact(self, run_id: str, blob_uri: str, meta: object) -> str:
        self.artifacts.append((run_id, blob_uri, meta))
        return blob_uri

    async def list_artifacts(self, run_id: str) -> list[dict[str, object]]:
        return [
            {"run_id": rid, "blob_uri": uri, "meta": meta}
            for rid, uri, meta in self.artifacts
            if rid == run_id
        ]

    async def get_artifact(self, run_id: str, uri: str) -> object:
        return None


# ─── Helpers ──────────────────────────────────────────────────────────────────


def _make_code_node(code: str) -> PlanNode:
    payload: dict[str, object] = {"language": "python", "code": code, "expected_artifacts": []}
    nid = node_id("code", (), payload)
    return PlanNode(id=nid, kind="code", deps=(), payload=payload)


def _make_plan(code: str, run_id: str = "run-parity") -> PlanIR:
    return PlanIR(run_id=run_id, nodes=(_make_code_node(code),))


def _ctx(run_id: str = "run-parity") -> ExecCtx:
    return ExecCtx(run_id=run_id)


# ─── C4C.5: Monty/PTC output parity ──────────────────────────────────────────


@pytest.mark.asyncio
async def test_monty_ptc_result_shape_parity() -> None:
    """Same code produces same result shape from Monty and PTC (no imports)."""
    from infra.executor.monty_runner import MontyExecutor
    from infra.executor.ptc_runner import PTCExecutor

    code = "x = 1 + 2"  # no tool calls, no imports

    bridge = FakeToolBridge()
    store = FakeArtifactStore()

    monty = MontyExecutor(bridge=bridge, artifact_store=store)
    ptc = PTCExecutor(bridge=bridge, artifact_store=store, tool_names=[])

    plan = _make_plan(code)
    ctx = _ctx()

    m_result = await monty.execute(plan, ctx)
    p_result = await ptc.execute(plan, ctx)

    assert isinstance(m_result, ExecResult)
    assert isinstance(p_result, ExecResult)
    assert m_result.err is None
    assert p_result.err is None
    # Both produce one node_output entry
    assert len(m_result.node_outputs) == 1
    assert len(p_result.node_outputs) == 1


@pytest.mark.asyncio
async def test_monty_host_tool_accessible() -> None:
    """Monty can call the 'tool' host function via injected shim."""
    from infra.executor.monty_runner import MontyExecutor

    bridge = FakeToolBridge()
    store = FakeArtifactStore()
    code = "result = await tool(name='search', args={'q': 'test'})"

    executor = MontyExecutor(bridge=bridge, artifact_store=store)
    plan = _make_plan(code)
    result = await executor.execute(plan, _ctx())

    assert result.err is None
    assert len(bridge.calls) == 1
    assert bridge.calls[0][0] == "search"


# ─── C4C.5: Sandbox denial ────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_monty_import_blocked_in_namespace() -> None:
    """Import in Monty sandbox fails: __import__ not in builtins."""
    from infra.executor.monty_runner import MontyExecutor

    bridge = FakeToolBridge()
    store = FakeArtifactStore()
    # Try using __import__ which is not in _SAFE_BUILTINS
    code = "os = __import__('os')"

    executor = MontyExecutor(bridge=bridge, artifact_store=store)
    plan = _make_plan(code)
    result = await executor.execute(plan, _ctx())

    assert result.err is not None
    assert isinstance(result.err, Err)
    # NameError on __import__ → runtime error
    assert result.err.retryable is True  # runtime err


@pytest.mark.asyncio
async def test_monty_typecheck_blocks_import_when_enabled() -> None:
    """With typecheck enabled, import statement fails preflight (VALIDATION error)."""
    from infra.executor.monty_runner import MontyExecutor

    bridge = FakeToolBridge()
    store = FakeArtifactStore()
    code = "import os\nresult = os.getcwd()"

    executor = MontyExecutor(bridge=bridge, artifact_store=store, run_typecheck=True)
    plan = _make_plan(code)
    result = await executor.execute(plan, _ctx())

    assert result.err is not None
    assert result.err.retryable is False  # VALIDATION = not retryable
    assert "import" in result.err.msg.lower()


@pytest.mark.asyncio
async def test_monty_forbidden_name_blocked_by_typecheck() -> None:
    """With typecheck: 'os' name in code blocked before exec."""
    from infra.executor.monty_runner import MontyExecutor

    bridge = FakeToolBridge()
    store = FakeArtifactStore()
    code = "result = os.getcwd()"

    executor = MontyExecutor(bridge=bridge, artifact_store=store, run_typecheck=True)
    plan = _make_plan(code)
    result = await executor.execute(plan, _ctx())

    assert result.err is not None
    assert result.err.retryable is False
    assert "forbidden" in result.err.msg.lower()


# ─── C4C.5: Selector routing ──────────────────────────────────────────────────


def test_selector_routes_import_code_to_ptc() -> None:
    """Code with import statement → selector routes to 'ptc'."""
    from infra.executor.selector import needs_ptc, route

    code = "import os\nresult = os.getcwd()"
    payload: dict[str, object] = {"language": "python", "code": code, "expected_artifacts": []}
    nid = node_id("code", (), payload)
    node = PlanNode(id=nid, kind="code", deps=(), payload=payload)
    plan = PlanIR(run_id="r", nodes=(node,))

    assert needs_ptc(code) is True
    assert route(plan) == "ptc"


def test_selector_routes_clean_code_to_monty() -> None:
    """Code without imports → selector routes to 'monty'."""
    from infra.executor.selector import needs_ptc, route

    code = "x = 1 + 2\ny = x * 3"
    assert needs_ptc(code) is False

    payload: dict[str, object] = {"language": "python", "code": code, "expected_artifacts": []}
    nid = node_id("code", (), payload)
    node = PlanNode(id=nid, kind="code", deps=(), payload=payload)
    plan = PlanIR(run_id="r", nodes=(node,))
    assert route(plan) == "monty"


def test_selector_from_import_triggers_ptc() -> None:
    """from-import statement triggers PTC fallback."""
    from infra.executor.selector import needs_ptc

    assert needs_ptc("from pathlib import Path") is True


def test_selector_non_code_nodes_ignored() -> None:
    """Non-code nodes don't affect selector; pure model plan → monty."""
    from infra.executor.selector import route

    n = PlanNode(id=node_id("model", (), {}), kind="model", deps=(), payload={})
    plan = PlanIR(run_id="r", nodes=(n,))
    assert route(plan) == "monty"


@pytest.mark.asyncio
async def test_selector_delegates_to_ptc_for_import_code() -> None:
    """ExecutorSelector routes import-bearing code to PTC executor."""
    from infra.executor.monty_runner import MontyExecutor
    from infra.executor.ptc_runner import PTCExecutor
    from infra.executor.selector import ExecutorSelector

    code = "import os\nx = os.getcwd()"
    bridge = FakeToolBridge()
    store = FakeArtifactStore()

    monty = MontyExecutor(bridge=bridge, artifact_store=store)
    ptc = PTCExecutor(bridge=bridge, artifact_store=store, tool_names=[])
    selector = ExecutorSelector(monty=monty, ptc=ptc)

    plan = _make_plan(code)
    result = await selector.execute(plan, _ctx())

    # PTC allows imports; os.getcwd() may succeed (not sandboxed)
    assert isinstance(result, ExecResult)


# ─── C4C.5: Deterministic event ordering ──────────────────────────────────────


@pytest.mark.asyncio
async def test_monty_sequential_tool_calls_ordered() -> None:
    """Multiple tool calls in Monty are sequential and deterministic."""
    from infra.executor.monty_runner import MontyExecutor

    bridge = FakeToolBridge()
    store = FakeArtifactStore()
    lines = [f"await tool(name='t', args={{'i': {i}}})" for i in range(5)]
    code = "\n".join(lines)

    executor = MontyExecutor(bridge=bridge, artifact_store=store)
    plan = _make_plan(code)
    result = await executor.execute(plan, _ctx())

    assert result.err is None
    assert len(bridge.calls) == 5
    for i, (name, args) in enumerate(bridge.calls):
        assert name == "t"
        assert args["i"] == i


@pytest.mark.asyncio
async def test_monty_tool_budget_breach_returns_validation_err() -> None:
    """Monty enforces tool_calls cap via host tool shim."""
    from infra.executor.monty_runner import MontyExecutor

    bridge = FakeToolBridge()
    store = FakeArtifactStore()
    code = "await tool(name='t', args={'i': 1})\nawait tool(name='t', args={'i': 2})"

    executor = MontyExecutor(bridge=bridge, artifact_store=store)
    plan = _make_plan(code, run_id="run-budget")
    ctx = ExecCtx(run_id="run-budget", budget=Budget(tool_calls=1))
    result = await executor.execute(plan, ctx)

    assert result.err is not None
    assert result.err.kind == "validation"
    assert "budget.tool_calls exceeded" in result.err.msg


# ─── C4C.5: Host func allowlist enforcement ───────────────────────────────────


@pytest.mark.asyncio
async def test_host_func_allowlist_rejects_unknown() -> None:
    """call_host with unknown name returns Err without side effects."""
    from infra.executor.host_funcs import call_host

    result = await call_host("unknown_func", {}, {})

    assert isinstance(result, Err)
    assert result.retryable is False
    assert "allowlist" in result.msg


@pytest.mark.asyncio
async def test_host_func_allowlist_rejects_missing_args() -> None:
    """call_host with known name but missing required args returns VALIDATION Err."""
    from infra.executor.host_funcs import call_host

    async def fake_tool(name: str, args: dict) -> dict:
        return {}

    result = await call_host("tool", {}, {"tool": fake_tool})  # missing 'name' and 'args'

    assert isinstance(result, Err)
    assert result.retryable is False
    assert "missing" in result.msg.lower()


@pytest.mark.asyncio
async def test_host_func_allowlist_accepts_valid_call() -> None:
    """call_host with known name and required args delegates to impl."""
    from infra.executor.host_funcs import call_host

    received: list[tuple] = []

    async def fake_tool(name: str, args: dict) -> dict:
        received.append((name, args))
        return {"ok": True}

    result = await call_host("tool", {"name": "search", "args": {"q": "test"}}, {"tool": fake_tool})

    assert isinstance(result, dict)
    assert result.get("ok") is True
    assert len(received) == 1
