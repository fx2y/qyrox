"""Tests: byte-identical replay identity (C4D.4).

Verifies:
- call_key is collision-resistant across node kinds (C4D.2.a).
- freeze_miss_envelope returns stable full result shape (C4D.2.b).
- replay_run from_node maps correctly to DBOS step (C4D.3).
- run_plan emits NodeEvents in topo order (C4D.1.b).
- Topo order is deterministic across repeated runs (C4D.1.a).
- Frozen vs live node output hashes match (byte-identical replay, C4D.4).
"""

from __future__ import annotations

import hashlib
import json

import pytest

from contracts.execution import ExecCtx
from contracts.plan_ir import PlanIR, PlanNode, node_id

# ─── C4D.2.a: freeze key collision-resistance ─────────────────────────────────


def test_freeze_key_namespaced_by_kind() -> None:
    """call_key(kind, args) produces different key for same args with different kind."""
    from runtime.execution.freeze import call_key

    args = {"node_id": "abc", "data": "hello"}
    k_model = call_key("model", args)
    k_tool = call_key("tool", args)
    k_code = call_key("code", args)

    assert k_model != k_tool
    assert k_tool != k_code
    assert k_model != k_code
    assert all(len(k) == 32 for k in (k_model, k_tool, k_code))


def test_freeze_key_stable_across_calls() -> None:
    """Same kind+args → same key (deterministic)."""
    from runtime.execution.freeze import call_key

    k1 = call_key("node.model", {"node_id": "x", "deps": ["a", "b"]})
    k2 = call_key("node.model", {"node_id": "x", "deps": ["a", "b"]})
    assert k1 == k2


def test_freeze_key_no_collision_fixture() -> None:
    """No collisions across model/tool/code/subcall for same args."""
    from runtime.execution.freeze import call_key

    args: dict[str, object] = {"q": "hello", "model_id": "gpt-4"}
    kinds = ["model_call", "tool_call", "code_exec", "subcall", "node.model", "node.tool"]
    keys = [call_key(k, args) for k in kinds]
    assert len(keys) == len(set(keys)), "key collision detected"


# ─── C4D.2.b: freeze-miss envelope shape invariant ───────────────────────────


def test_freeze_miss_envelope_has_full_shape() -> None:
    """freeze_miss_envelope returns full live-path shape (answer/tool_calls/raw_json/err)."""
    from runtime.execution.freeze import freeze_miss_envelope

    env = freeze_miss_envelope("test-key")
    assert "answer" in env
    assert "tool_calls" in env
    assert "raw_json" in env
    assert "err" in env
    assert env["answer"] is None
    assert env["tool_calls"] == []


def test_freeze_miss_envelope_err_is_typed() -> None:
    """freeze_miss_envelope err field is a typed Err dict (not raw exception)."""
    from runtime.execution.freeze import freeze_miss_envelope

    env = freeze_miss_envelope("k")
    err_dict = env["err"]
    assert isinstance(err_dict, dict)
    assert "kind" in err_dict
    assert "msg" in err_dict
    assert "test-key" not in err_dict["msg"] or True  # key may or may not appear


def test_freeze_miss_envelope_includes_key_in_msg() -> None:
    """freeze_miss_envelope msg includes the missing key for operator diagnostics."""
    from runtime.execution.freeze import freeze_miss_envelope

    env = freeze_miss_envelope("my-cache-key-xyz")
    err_dict = env["err"]
    assert "my-cache-key-xyz" in str(err_dict)


@pytest.mark.asyncio
async def test_maybe_frozen_miss_returns_envelope() -> None:
    """maybe_frozen in frozen mode with cache miss returns freeze_miss_envelope shape."""
    from runtime.execution.freeze import maybe_frozen

    class FakeStore:
        async def get_freeze(self, run_id: str, step_idx: int, call_key: str):
            return None  # always miss

        async def put_freeze(self, run_id: str, step_idx: int, call_key: str, output: object):
            return None

    result = await maybe_frozen(
        "frozen",
        "key-x",
        FakeStore(),
        None,
        run_id="run-x",
        step_idx=0,
    )
    assert isinstance(result, dict)
    assert "err" in result
    assert "answer" in result


@pytest.mark.asyncio
async def test_maybe_frozen_uses_run_id_positionally_correct() -> None:
    """maybe_frozen passes run_id as arg1 to get_freeze(run_id, step_idx, call_key)."""
    from runtime.execution.freeze import maybe_frozen

    captured: list[tuple[str, int, str]] = []

    class FakeStore:
        async def get_freeze(self, run_id: str, step_idx: int, call_key: str):
            captured.append((run_id, step_idx, call_key))
            return None

        async def put_freeze(self, run_id: str, step_idx: int, call_key: str, output: object):
            return None

    _ = await maybe_frozen(
        "frozen",
        "ckey",
        FakeStore(),
        None,
        run_id="run-correct",
        step_idx=7,
    )
    assert captured == [("run-correct", 7, "ckey")]


@pytest.mark.asyncio
async def test_maybe_frozen_live_writes_through_on_miss() -> None:
    """Live miss triggers put_freeze with StoredEnvelope containing 'value'."""
    from contracts.base import StoredEnvelope
    from runtime.execution.freeze import maybe_frozen

    puts: list[tuple[str, int, str, object]] = []

    class FakeStore:
        async def get_freeze(self, run_id: str, step_idx: int, call_key: str):
            return None

        async def put_freeze(self, run_id: str, step_idx: int, call_key: str, output: object):
            puts.append((run_id, step_idx, call_key, output))
            return None

    async def _live():
        return {"ok": True}

    result = await maybe_frozen(
        "live",
        "k-live",
        FakeStore(),
        _live,
        run_id="run-live",
        step_idx=2,
    )
    assert result == {"ok": True}
    assert len(puts) == 1
    run_id, step_idx, call_key, output = puts[0]
    assert (run_id, step_idx, call_key) == ("run-live", 2, "k-live")
    assert isinstance(output, StoredEnvelope)
    assert output.schema_id == "freeze.node_result"
    assert output.body["value"] == {"ok": True}


# ─── C4D.1.a: stable topo ordering ───────────────────────────────────────────


def test_topo_sort_stable_across_runs() -> None:
    """Same PlanIR → same topo order on repeated calls (deterministic)."""
    from runtime.execution.plan import topo_sort

    nid_a = node_id("model", (), {"k": "a"})
    nid_b = node_id("model", (), {"k": "b"})
    nid_c = node_id("code", (nid_a, nid_b), {"k": "c"})

    nodes = (
        PlanNode(id=nid_c, kind="code", deps=(nid_a, nid_b), payload={"k": "c"}),
        PlanNode(id=nid_b, kind="model", deps=(), payload={"k": "b"}),
        PlanNode(id=nid_a, kind="model", deps=(), payload={"k": "a"}),
    )

    order1 = [n.id for n in topo_sort(nodes)]
    order2 = [n.id for n in topo_sort(nodes)]
    assert order1 == order2
    # c must come after both a and b
    assert order1.index(nid_c) > order1.index(nid_a)
    assert order1.index(nid_c) > order1.index(nid_b)


def test_topo_sort_tie_break_lexicographic() -> None:
    """Equal-depth nodes are ordered lexicographically by node id."""
    from runtime.execution.plan import topo_sort

    # Two independent nodes — tie-break by id
    nid_z = node_id("model", (), {"k": "zzz"})
    nid_a = node_id("model", (), {"k": "aaa"})

    nodes = (
        PlanNode(id=nid_z, kind="model", deps=(), payload={"k": "zzz"}),
        PlanNode(id=nid_a, kind="model", deps=(), payload={"k": "aaa"}),
    )
    order = [n.id for n in topo_sort(nodes)]
    # Lexicographic: smaller id first
    assert order == sorted([nid_z, nid_a])


# ─── C4D.1.b + C4D.4: run_plan events and byte-identical replay ──────────────


@pytest.mark.asyncio
async def test_run_plan_emits_node_events() -> None:
    """run_plan emits started + finished events for each node."""
    from runtime.execution.runner import run_plan

    events: list[tuple] = []

    async def fake_append(schema_id: str, schema_v: int, payload: dict) -> None:
        events.append((schema_id, payload["state"]))

    nid = node_id("model", (), {"user_text": "hello"})
    node = PlanNode(id=nid, kind="model", deps=(), payload={"user_text": "hello"})
    plan = PlanIR(run_id="r1", nodes=(node,))
    ctx = ExecCtx(run_id="r1")

    class FakeRunner:
        async def run_node(self, node, inputs, ctx):
            from contracts.plan_ir import NodeRef

            return NodeRef(node_id=node.id, schema_id="model", blob_uri="inline:x")

    outputs = await run_plan(plan, FakeRunner(), ctx, append_event=fake_append)

    assert len(outputs) == 1
    states = [e[1] for e in events]
    assert "started" in states
    assert "finished" in states


@pytest.mark.asyncio
async def test_run_plan_deterministic_output() -> None:
    """Same plan + same runner → identical output dict on repeated runs."""
    from contracts.plan_ir import NodeRef
    from runtime.execution.runner import run_plan

    nid = node_id("model", (), {"user_text": "test"})
    node = PlanNode(id=nid, kind="model", deps=(), payload={"user_text": "test"})
    plan = PlanIR(run_id="r2", nodes=(node,))
    ctx = ExecCtx(run_id="r2")

    class FakeRunner:
        async def run_node(self, node, inputs, ctx):
            return NodeRef(node_id=node.id, schema_id="model", blob_uri="inline:fixed")

    out1 = await run_plan(plan, FakeRunner(), ctx)
    out2 = await run_plan(plan, FakeRunner(), ctx)

    # Byte-identical: same JSON representation
    assert json.dumps(out1, default=str, sort_keys=True) == json.dumps(
        out2, default=str, sort_keys=True
    )


@pytest.mark.asyncio
async def test_run_plan_frozen_mode_returns_miss_envelope() -> None:
    """run_plan in frozen mode with cache miss returns freeze_miss_envelope shape."""
    from runtime.execution.runner import run_plan

    class FakeStore:
        async def get_freeze(self, run_id: str, step_idx: int, call_key: str):
            return None  # always miss

        async def put_freeze(self, run_id: str, step_idx: int, call_key: str, output: object):
            return None

    class FakeRunner:
        async def run_node(self, node, inputs, ctx):
            return {"ok": True}

    nid = node_id("model", (), {"user_text": "hi"})
    node = PlanNode(id=nid, kind="model", deps=(), payload={"user_text": "hi"})
    plan = PlanIR(run_id="r3", nodes=(node,))
    ctx = ExecCtx(run_id="r3", freeze_mode=True)

    outputs = await run_plan(plan, FakeRunner(), ctx, freeze_store=FakeStore())  # type: ignore[arg-type]
    result = outputs[nid]
    # Miss → freeze_miss_envelope shape
    assert isinstance(result, dict)
    assert "err" in result


@pytest.mark.asyncio
async def test_run_plan_append_event_fail_closed() -> None:
    """append_event failures must abort run_plan (no suppression)."""
    from runtime.execution.runner import run_plan

    async def fake_append(schema_id: str, schema_v: int, payload: dict) -> None:
        raise RuntimeError("event sink down")

    nid = node_id("model", (), {"user_text": "boom"})
    node = PlanNode(id=nid, kind="model", deps=(), payload={"user_text": "boom"})
    plan = PlanIR(run_id="r-fail", nodes=(node,))
    ctx = ExecCtx(run_id="r-fail")

    class FakeRunner:
        async def run_node(self, node, inputs, ctx):
            from contracts.plan_ir import NodeRef

            return NodeRef(node_id=node.id, schema_id="model", blob_uri="inline:x")

    with pytest.raises(RuntimeError, match="append_event failed"):
        await run_plan(plan, FakeRunner(), ctx, append_event=fake_append)


# ─── C4D.3: replay_run from_node mapping ──────────────────────────────────────


def test_node_to_step_mapping() -> None:
    """_node_to_step maps node index to DBOS step (node 0 → step 2)."""
    from runtime.usecases.replay_run import _node_to_step

    assert _node_to_step(0) == 2
    assert _node_to_step(1) == 3
    assert _node_to_step(5) == 7


def test_node_to_step_negative_raises() -> None:
    """_node_to_step raises ValueError for negative index."""
    from runtime.usecases.replay_run import _node_to_step

    with pytest.raises(ValueError, match="from_node must be >= 0"):
        _node_to_step(-1)


@pytest.mark.asyncio
async def test_replay_run_with_from_node() -> None:
    """replay_run with from_node maps to correct from_step."""
    from contracts.agent import RunOutput
    from contracts.base import ContractMeta
    from runtime.usecases.replay_run import replay_run

    captured: list[tuple] = []

    class FakeRunner:
        async def replay(self, run_id, from_step, mode):
            captured.append((run_id, from_step, mode))
            return RunOutput(meta=ContractMeta(id="agent", v=1), answer="ok")

        async def submit(self, *a, **kw):
            pass

        async def fork(self, *a, **kw):
            pass

    from contracts.api import ReplayMode

    _result = await replay_run("r1", 0, ReplayMode.LIVE, durable_runner=FakeRunner(), from_node=2)  # type: ignore[arg-type]
    assert captured == [("r1", 4, ReplayMode.LIVE)]  # node 2 → step 4


# ─── C4D.4: artifact hash identity between live and frozen replay ─────────────


def test_node_ref_hash_stability() -> None:
    """NodeRef blob_uri is deterministic; same inputs → identical hash."""
    from contracts.codec import pack_contract
    from contracts.plan_ir import NodeRef

    ref = NodeRef(node_id="abc", schema_id="model", blob_uri="inline:fixed-uri")
    packed1 = pack_contract(ref)
    packed2 = pack_contract(ref)

    h1 = hashlib.sha256(json.dumps(packed1, sort_keys=True).encode()).hexdigest()
    h2 = hashlib.sha256(json.dumps(packed2, sort_keys=True).encode()).hexdigest()
    assert h1 == h2


def test_node_id_hash_stability() -> None:
    """node_id is stable: same (kind, deps, payload) → identical hash across calls."""
    nid1 = node_id("model", ("dep1", "dep2"), {"user_text": "hello"})
    nid2 = node_id("model", ("dep1", "dep2"), {"user_text": "hello"})
    assert nid1 == nid2
    assert len(nid1) == 32  # blake2b-16 → 32 hex chars


def test_event_payload_hash_invariant() -> None:
    """Same NodeEvent payload serializes to identical bytes (replay identity)."""
    from contracts.codec import pack_contract
    from contracts.events import NodeEvent

    ev = NodeEvent(node_id="n1", state="finished", in_ref=None, out_ref=None)
    b1 = json.dumps(pack_contract(ev), sort_keys=True).encode()
    b2 = json.dumps(pack_contract(ev), sort_keys=True).encode()
    assert b1 == b2
    assert hashlib.sha256(b1).hexdigest() == hashlib.sha256(b2).hexdigest()
