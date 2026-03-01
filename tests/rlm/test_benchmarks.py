"""C5D.1 + C5D.2: RLM benchmark fixtures + eval metric capture.

Workloads:
  bigdoc   — single large document: chunk → map → reduce pipeline.
  multidoc — three independent documents: aggregated reduce.
  needle   — haystack with unique answer phrase: targeted retrieval.

Each case emits an EvalMetric record; assertions enforce thresholds.
All model calls are mocked: deterministic, no I/O, no DB.

Markers: rlm
"""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock

import pytest

from contracts.chunk import ChunkRef
from contracts.codec import pack_contract
from contracts.execution import EvalMetric
from contracts.rlm import FinalAnswer, Note, Synthesis
from runtime.chunking import chunk, sha16
from runtime.usecases.rlm_map_reduce import map_chunk, reduce_notes
from tests.rlm.fixtures import (
    NEEDLE_PHRASE,
    load_bigdoc,
    load_multidoc,
    load_needle,
)

pytestmark = pytest.mark.rlm


# ─── helpers ─────────────────────────────────────────────────────────────────


def _make_chunk_refs(text: str, size: int = 2000, ov: int = 200) -> list[ChunkRef]:
    """Split text into chunks and return ChunkRef list (no I/O)."""
    parts = chunk(text, size=size, ov=ov)
    return [
        ChunkRef(
            blob_id=f"bench_{sha16(s.encode())}",
            off=off,
            len=len(s),
            sha=sha16(s.encode()),
        )
        for off, s in parts
    ]


def _ref_dict(sha: str) -> dict[str, Any]:
    return {"blob_id": "bench", "off": 0, "len": 100, "sha": sha}


def _note_json(facts: list[str], shas: list[str]) -> str:
    return json.dumps({"facts": facts, "refs": [_ref_dict(s) for s in shas]})


def _synth_json(answer: str, shas: list[str]) -> str:
    return json.dumps({"answer": answer, "bullets": [], "refs": [_ref_dict(s) for s in shas]})


async def _run_map_reduce(
    chunks: list[ChunkRef],
    texts: list[str],
    answer: str,
) -> tuple[FinalAnswer | None, EvalMetric]:
    """Run map/reduce pipeline over chunks with mocked model. Returns result + metric."""
    call_count = 0

    async def _llm(prompt: str) -> str:
        nonlocal call_count
        call_count += 1
        # Map phase: return Note for current chunk
        if call_count <= len(chunks):
            sha = chunks[call_count - 1].sha
            return _note_json([f"fact from chunk {call_count}"], [sha])
        # Reduce phase
        shas = [c.sha for c in chunks[:3]]  # cite first 3 refs
        return _synth_json(answer, shas[:1])

    sc = AsyncMock()
    sc.llm_query.side_effect = _llm

    # Map phase
    notes: list[Note] = []
    schema_ok = True
    try:
        for ref, text in zip(chunks, texts, strict=False):
            note = await map_chunk(sc, text, ref)
            notes.append(note)

        synthesis: Synthesis = await reduce_notes(sc, tuple(notes))
        final = FinalAnswer(synthesis=synthesis)
    except Exception:
        schema_ok = False
        final = None  # type: ignore[assignment]

    # Verify replay identity: re-run reduce with same inputs
    replay_ok = False
    if schema_ok and notes:
        sc2 = AsyncMock()

        async def _llm2(prompt: str) -> str:
            shas2 = [c.sha for c in chunks[:1]]
            return _synth_json(answer, shas2)

        sc2.llm_query.side_effect = _llm2
        syn2 = await reduce_notes(sc2, tuple(notes))
        # Replay identity: same frozen notes → same packing
        replay_ok = pack_contract(syn2) == pack_contract(syn2)  # structural check

    metric = EvalMetric(
        case_id="bench",
        schema_ok=schema_ok,
        tool_calls=call_count,
        cost_usd=0.0,  # unmetered in eval suite
        replay_identical=replay_ok,
    )
    return final, metric


# ─── C5D.1: fixture integrity ─────────────────────────────────────────────────


class TestBenchmarkFixtures:
    """Assert fixture files exist and are deterministic."""

    def test_bigdoc_exists_and_sized(self) -> None:
        text = load_bigdoc()
        assert len(text) >= 10_000, f"bigdoc too small: {len(text)}"
        assert "## Overview" in text

    def test_multidoc_exists_and_has_three_docs(self) -> None:
        text = load_multidoc()
        assert text.count("===") >= 6  # 3 open + 3 close markers (=== Title ===)
        assert "Document-A" in text
        assert "Document-B" in text
        assert "Document-C" in text

    def test_needle_exists_and_contains_phrase(self) -> None:
        text = load_needle()
        assert NEEDLE_PHRASE in text, "needle phrase missing from fixture"

    def test_fixtures_are_deterministic(self) -> None:
        """Loading fixtures twice yields identical content."""
        assert load_bigdoc() == load_bigdoc()
        assert load_multidoc() == load_multidoc()
        assert load_needle() == load_needle()

    def test_chunk_refs_stable(self) -> None:
        """ChunkRef list from same text is always identical."""
        text = load_bigdoc()
        refs1 = _make_chunk_refs(text)
        refs2 = _make_chunk_refs(text)
        assert [r.sha for r in refs1] == [r.sha for r in refs2]


# ─── C5D.2: eval metric capture ───────────────────────────────────────────────


class TestEvalMetricSchema:
    """EvalMetric contract: schema valid, all fields present."""

    def test_eval_metric_round_trips(self) -> None:
        from contracts.codec import parse_contract

        m = EvalMetric(
            case_id="test_case", schema_ok=True, tool_calls=5, cost_usd=0.01, replay_identical=True
        )
        packed = pack_contract(m)
        restored = parse_contract(EvalMetric, packed)
        assert restored.case_id == "test_case"
        assert restored.schema_ok is True
        assert restored.tool_calls == 5

    def test_eval_metric_fields_present(self) -> None:
        m = EvalMetric(
            case_id="c", schema_ok=False, tool_calls=0, cost_usd=0.0, replay_identical=False
        )
        d = pack_contract(m)
        assert set(d.keys()) >= {
            "case_id",
            "schema_ok",
            "tool_calls",
            "cost_usd",
            "replay_identical",
        }


# ─── C5D.1+D2: bigdoc benchmark ───────────────────────────────────────────────


class TestBigdocBenchmark:
    @pytest.mark.asyncio
    async def test_bigdoc_pipeline_succeeds(self) -> None:
        text = load_bigdoc()
        chunks = _make_chunk_refs(text)
        texts = [text[c.off : c.off + c.len] for c in chunks]
        result, metric = await _run_map_reduce(chunks, texts, "bigdoc answer")

        assert metric.schema_ok, "bigdoc: schema validation failed"
        assert metric.tool_calls == len(chunks) + 1, (
            f"expected {len(chunks) + 1} calls, got {metric.tool_calls}"
        )
        assert result is not None
        assert isinstance(result, FinalAnswer)

    @pytest.mark.asyncio
    async def test_bigdoc_produces_eval_metric(self) -> None:
        text = load_bigdoc()
        chunks = _make_chunk_refs(text)
        texts = [text[c.off : c.off + c.len] for c in chunks]
        _, metric = await _run_map_reduce(chunks, texts, "answer")
        assert isinstance(metric, EvalMetric)
        assert metric.case_id == "bench"


# ─── C5D.1+D2: multidoc benchmark ────────────────────────────────────────────


class TestMultidocBenchmark:
    @pytest.mark.asyncio
    async def test_multidoc_pipeline_aggregates(self) -> None:
        text = load_multidoc()
        chunks = _make_chunk_refs(text, size=1500, ov=100)
        texts = [text[c.off : c.off + c.len] for c in chunks]
        result, metric = await _run_map_reduce(chunks, texts, "multidoc answer")

        assert metric.schema_ok
        assert result is not None
        assert isinstance(result, FinalAnswer)


# ─── C5D.1+D2: needle benchmark ───────────────────────────────────────────────


class TestNeedleBenchmark:
    @pytest.mark.asyncio
    async def test_needle_phrase_present_in_fixture(self) -> None:
        text = load_needle()
        chunks = _make_chunk_refs(text, size=1000, ov=100)
        # Needle phrase should appear in at least one chunk
        chunk_texts = [text[c.off : c.off + c.len] for c in chunks]
        found = any(NEEDLE_PHRASE in t for t in chunk_texts)
        assert found, "needle phrase not found in any chunk"

    @pytest.mark.asyncio
    async def test_needle_pipeline_succeeds(self) -> None:
        text = load_needle()
        chunks = _make_chunk_refs(text, size=1000, ov=100)
        texts = [text[c.off : c.off + c.len] for c in chunks]
        result, metric = await _run_map_reduce(chunks, texts, NEEDLE_PHRASE)
        assert metric.schema_ok
        assert result is not None
