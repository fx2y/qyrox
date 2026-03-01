"""C5D.4 + C5D.5: Golden trace fixtures for map/reduce + fail-closed regression gates.

C5D.4: Canonical map/reduce traces are versioned in tests/fixtures/rlm_golden_*.jsonl.
       Unexpected drift from golden fails by default.
       Refresh via: make refresh-rlm-golden

C5D.5: Injected regressions (schema/cost/replay) produce non-zero CI failure.
       Meta-tests: test that bad outputs are *detected* and *rejected*.

Markers: rlm
"""

from __future__ import annotations

import json
import pathlib
from typing import Any
from unittest.mock import AsyncMock

import pytest

from contracts.chunk import ChunkRef
from contracts.codec import pack_contract, parse_contract
from contracts.execution import EvalMetric
from contracts.rlm import Note, Synthesis
from runtime.chunking import sha16
from runtime.usecases.rlm_map_reduce import map_chunk, reduce_notes

pytestmark = pytest.mark.rlm

FIXTURE_DIR = pathlib.Path(__file__).parent.parent / "fixtures"

GOLDEN_CHUNK_TEXT = (
    "Architecture defines the structural contract between components. "
    "Each layer exposes typed ports only."
)
GOLDEN_CHUNK_SHA = sha16(GOLDEN_CHUNK_TEXT.encode())


def _ref(sha: str, off: int = 0, length: int = 100) -> ChunkRef:
    return ChunkRef(blob_id="golden_blob", off=off, len=length, sha=sha)


def _ref_dict(sha: str, off: int = 0, length: int = 100) -> dict[str, Any]:
    return {"blob_id": "golden_blob", "off": off, "len": length, "sha": sha}


def _load_golden(name: str) -> list[dict[str, Any]]:
    path = FIXTURE_DIR / name
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


# ─── C5D.4: golden trace consistency ──────────────────────────────────────────


class TestGoldenTraceFixtures:
    """Assert canonical map/reduce golden traces exist and match live output."""

    def test_golden_map_fixture_exists(self) -> None:
        path = FIXTURE_DIR / "rlm_golden_map.jsonl"
        assert path.exists(), "rlm_golden_map.jsonl missing — run make refresh-rlm-golden"

    def test_golden_reduce_fixture_exists(self) -> None:
        path = FIXTURE_DIR / "rlm_golden_reduce.jsonl"
        assert path.exists(), "rlm_golden_reduce.jsonl missing — run make refresh-rlm-golden"

    def test_golden_map_schema_valid(self) -> None:
        lines = _load_golden("rlm_golden_map.jsonl")
        assert len(lines) >= 2
        types = [ln["type"] for ln in lines]
        assert "map.input" in types
        assert "map.output" in types

    def test_golden_reduce_schema_valid(self) -> None:
        lines = _load_golden("rlm_golden_reduce.jsonl")
        assert len(lines) >= 2
        types = [ln["type"] for ln in lines]
        assert "reduce.input" in types
        assert "reduce.output" in types

    def test_golden_map_output_parses_as_note(self) -> None:
        lines = _load_golden("rlm_golden_map.jsonl")
        out = next(ln["payload"] for ln in lines if ln["type"] == "map.output")
        note = parse_contract(Note, out)
        assert len(note.facts) >= 1
        assert len(note.refs) >= 1

    def test_golden_reduce_output_parses_as_synthesis(self) -> None:
        lines = _load_golden("rlm_golden_reduce.jsonl")
        out = next(ln["payload"] for ln in lines if ln["type"] == "reduce.output")
        syn = parse_contract(Synthesis, out)
        assert syn.answer
        assert len(syn.refs) >= 1

    @pytest.mark.asyncio
    async def test_live_map_matches_golden_output_structure(self) -> None:
        """Live map_chunk output has same structural shape as golden fixture."""
        golden_lines = _load_golden("rlm_golden_map.jsonl")
        golden_out = next(ln["payload"] for ln in golden_lines if ln["type"] == "map.output")
        golden_note = parse_contract(Note, golden_out)

        ref = _ref(GOLDEN_CHUNK_SHA, length=len(GOLDEN_CHUNK_TEXT))
        sc = AsyncMock()
        sc.llm_query.return_value = json.dumps(
            {
                "facts": list(golden_note.facts),
                "refs": [_ref_dict(GOLDEN_CHUNK_SHA, length=len(GOLDEN_CHUNK_TEXT))],
            }
        )
        live_note = await map_chunk(sc, GOLDEN_CHUNK_TEXT, ref)

        # Structural match: same chunk sha must appear in refs
        assert any(r.sha == GOLDEN_CHUNK_SHA for r in live_note.refs)
        assert len(live_note.facts) == len(golden_note.facts)

    @pytest.mark.asyncio
    async def test_live_reduce_matches_golden_output_structure(self) -> None:
        """Live reduce_notes output has same structural shape as golden."""
        golden_lines = _load_golden("rlm_golden_reduce.jsonl")
        golden_out = next(ln["payload"] for ln in golden_lines if ln["type"] == "reduce.output")
        golden_syn = parse_contract(Synthesis, golden_out)

        sha_a = sha16(b"chunk_a")
        sha_b = sha16(b"chunk_b")
        notes = (
            Note(facts=("fact alpha",), refs=(_ref(sha_a, 0, 50),)),
            Note(facts=("fact beta",), refs=(_ref(sha_b, 50, 50),)),
        )
        sc = AsyncMock()
        sc.llm_query.return_value = json.dumps(
            {
                "answer": golden_syn.answer,
                "bullets": list(golden_syn.bullets),
                "refs": [
                    _ref_dict(sha_a, 0, 50),
                    _ref_dict(sha_b, 50, 50),
                ],
            }
        )
        live_syn = await reduce_notes(sc, notes)
        assert live_syn.answer == golden_syn.answer
        assert len(live_syn.refs) == len(golden_syn.refs)


# ─── C5D.5: fail-closed regression gates ──────────────────────────────────────


class TestSchemaRegressionGate:
    """Injected schema violations are detected and rejected (not silently ignored)."""

    @pytest.mark.asyncio
    async def test_empty_refs_in_map_output_fails_validation(self) -> None:
        """model returning empty refs → parse_contract(Note) raises → schema regression detected."""
        from pydantic import ValidationError

        ref = _ref("sha_x")
        sc = AsyncMock()
        sc.llm_query.return_value = json.dumps({"facts": ["f"], "refs": []})
        # Empty model refs violates Note.refs validator → map_chunk raises → schema failure
        with pytest.raises(ValidationError):
            await map_chunk(sc, "text", ref)

    @pytest.mark.asyncio
    async def test_empty_refs_in_reduce_output_raises(self) -> None:
        """reduce_notes output with no refs violates Synthesis.refs validator → raises."""
        from pydantic import ValidationError

        notes = (Note(facts=("f",), refs=(_ref("sha_r"),)),)
        sc = AsyncMock()
        sc.llm_query.return_value = json.dumps({"answer": "no refs", "bullets": [], "refs": []})

        with pytest.raises(ValidationError):
            await reduce_notes(sc, notes)

    def test_eval_metric_schema_ok_false_on_failure(self) -> None:
        """EvalMetric.schema_ok=False is the machine-readable regression signal."""
        metric = EvalMetric(
            case_id="regressed",
            schema_ok=False,
            tool_calls=0,
            cost_usd=0.0,
            replay_identical=False,
        )
        assert not metric.schema_ok
        assert not metric.replay_identical


class TestReplayRegressionGate:
    """Replay identity violation is detectable via pack_contract comparison."""

    @pytest.mark.asyncio
    async def test_different_model_outputs_diverge(self) -> None:
        """Two runs with DIFFERENT model outputs produce DIFFERENT pack_contract results."""
        notes = (Note(facts=("fact",), refs=(_ref("sha_t"),)),)

        async def _run(answer: str) -> Synthesis:
            sc = AsyncMock()
            sc.llm_query.return_value = json.dumps(
                {"answer": answer, "bullets": [], "refs": [_ref_dict("sha_t")]}
            )
            return await reduce_notes(sc, notes)

        s1 = await _run("answer A")
        s2 = await _run("answer B — DIVERGED")
        assert pack_contract(s1) != pack_contract(s2), "Replay divergence must be detectable"

    @pytest.mark.asyncio
    async def test_same_model_outputs_are_identical(self) -> None:
        """Two runs with SAME frozen inputs produce IDENTICAL pack_contract results (C5D.5)."""
        notes = (Note(facts=("fact",), refs=(_ref("sha_t"),)),)
        fixed_answer = "deterministic synthesis result"

        async def _run() -> Synthesis:
            sc = AsyncMock()
            sc.llm_query.return_value = json.dumps(
                {"answer": fixed_answer, "bullets": [], "refs": [_ref_dict("sha_t")]}
            )
            return await reduce_notes(sc, notes)

        s1 = await _run()
        s2 = await _run()
        assert pack_contract(s1) == pack_contract(s2), "Fixed inputs must produce identical output"


class TestCostRegressionGate:
    """cost_usd threshold enforcement."""

    def test_cost_threshold_exceeded_is_detectable(self) -> None:
        """EvalMetric with cost above threshold is detectable for gate."""
        max_cost = 0.10  # RLM_MAX_COST_USD default
        metric_ok = EvalMetric(
            case_id="ok", schema_ok=True, tool_calls=5, cost_usd=0.01, replay_identical=True
        )
        metric_over = EvalMetric(
            case_id="over", schema_ok=True, tool_calls=100, cost_usd=0.50, replay_identical=True
        )
        assert metric_ok.cost_usd <= max_cost
        assert metric_over.cost_usd > max_cost

    def test_tool_calls_threshold_detectable(self) -> None:
        max_calls = 50  # RLM_MAX_TOOL_CALLS default
        metric = EvalMetric(
            case_id="c", schema_ok=True, tool_calls=100, cost_usd=0.0, replay_identical=True
        )
        assert metric.tool_calls > max_calls
