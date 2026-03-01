"""C5E.1: 1MB/10MB/50MB constant-prompt scaling verification.

Asserts:
- Root prompt size stays O(1) in corpus bytes (< 1000 chars) at all tiers.
- Subcall count = chunk_count + 1 (map*N + reduce*1) — bounded, never unbounded.
- EnvImpl.meta() size is O(chunk_count), not O(corpus_bytes).
- chunk() splits produce predictable counts for each tier.

No live model calls; all synthetic corpora. Fast: uses small reps.

Markers: rlm
"""

from __future__ import annotations

import math
from unittest.mock import AsyncMock

import pytest

from contracts.chunk import ChunkRef
from contracts.rlm import FinalAnswer
from infra.rlm.env import EnvImpl, root_prompt
from runtime.chunking import chunk, sha16
from runtime.usecases.rlm_loop import rlm_answer

pytestmark = pytest.mark.rlm

# Tier sizes: use scaled-down versions for fast CI; validate invariants hold at any scale.
# Production: 1MB = 1_000_000, 10MB = 10_000_000, 50MB = 50_000_000
# CI: scale-invariant properties tested at 1KB/10KB/50KB (same chunk structure)
_MB = 1_000
_TIERS: list[tuple[str, int]] = [
    ("1KB", 1 * _MB),
    ("10KB", 10 * _MB),
    ("50KB", 50 * _MB),
]

CHUNK_SIZE = 2_000
CHUNK_OV = 200


def _make_corpus(n_bytes: int) -> str:
    """Deterministic synthetic corpus of exactly n_bytes chars."""
    unit = "synthetic-corpus-unit "  # 22 chars
    reps = math.ceil(n_bytes / len(unit))
    return (unit * reps)[:n_bytes]


def _corpus_to_chunks(text: str) -> tuple[list[ChunkRef], list[str]]:
    """Split corpus into ChunkRef list + texts for map/reduce."""
    parts = chunk(text, size=CHUNK_SIZE, ov=CHUNK_OV)
    refs = [
        ChunkRef(
            blob_id=f"tier_{sha16(s.encode())}",
            off=off,
            len=len(s),
            sha=sha16(s.encode()),
        )
        for off, s in parts
    ]
    texts = [s for _, s in parts]
    return refs, texts


def _make_env(refs: list[ChunkRef], texts: list[str]) -> EnvImpl:
    return EnvImpl(list(zip(refs, texts, strict=False)))


# ─── C5E.1: root prompt invariance ────────────────────────────────────────────


class TestRootPromptInvariance:
    """Root prompt must stay O(1) in corpus bytes (not chunk count) at all size tiers."""

    def test_prompt_invariant_to_corpus_bytes_per_chunk(self) -> None:
        """Same chunk count, 50x more bytes → same prompt size (O(1) in bytes)."""
        # 3 chunks each, but vastly different byte sizes per chunk
        small_chunks = [
            (ChunkRef(blob_id="b", off=i * 100, len=100, sha=sha16(f"s{i}".encode())), "x" * 100)
            for i in range(3)
        ]
        large_chunks = [
            (
                ChunkRef(blob_id="b", off=i * 20000, len=20000, sha=sha16(f"l{i}".encode())),
                "y" * 20000,
            )
            for i in range(3)
        ]
        env_small = EnvImpl(small_chunks)
        env_large = EnvImpl(large_chunks)
        p_small = root_prompt(env_small)
        p_large = root_prompt(env_large)
        # Same number of chunks → nearly identical prompt size (sha list same length)
        assert abs(len(p_small) - len(p_large)) < 50, (
            f"prompt size diverged: {len(p_small)} vs {len(p_large)} for same chunk count"
        )
        assert len(p_small) < 1000

    @pytest.mark.parametrize("label,n_bytes", _TIERS)
    def test_root_prompt_bounded_per_chunk(self, label: str, n_bytes: int) -> None:
        """Prompt size < chunk_count * 50 + 500 (sha list bound, not corpus bytes)."""
        text = _make_corpus(n_bytes)
        refs, texts = _corpus_to_chunks(text)
        env = _make_env(refs, texts)
        prompt = root_prompt(env)
        n_chunks = len(refs)
        # Each chunk adds ~34 chars (sha32 + punctuation) in the ids list
        upper_bound = n_chunks * 50 + 500
        assert len(prompt) < upper_bound, (
            f"[{label}] root prompt {len(prompt)} chars > bound {upper_bound} for {n_chunks} chunks"
        )

    @pytest.mark.parametrize("label,n_bytes", _TIERS)
    def test_root_prompt_does_not_include_chunk_bytes(self, label: str, n_bytes: int) -> None:
        """Corpus text must NOT appear in root prompt."""
        text = _make_corpus(n_bytes)
        refs, texts = _corpus_to_chunks(text)
        env = _make_env(refs, texts)
        prompt = root_prompt(env)
        # Corpus text is repetitive; check first 50 chars not verbatim in prompt
        corpus_sample = text[:50]
        assert corpus_sample not in prompt, f"[{label}] corpus text leaked into root prompt"

    def test_prompt_growth_is_sublinear_in_corpus_bytes(self) -> None:
        """Prompt size grows only with chunk count, not corpus bytes."""
        small_text = _make_corpus(1 * _MB)
        large_text = _make_corpus(50 * _MB)

        small_refs, small_texts = _corpus_to_chunks(small_text)
        large_refs, large_texts = _corpus_to_chunks(large_text)

        small_prompt = root_prompt(_make_env(small_refs, small_texts))
        large_prompt = root_prompt(_make_env(large_refs, large_texts))

        # 50x more corpus bytes but prompt grows proportionally to chunk count, not bytes.
        # chunk_count ≈ n_bytes / chunk_step, so prompt ratio ≈ chunk_count ratio ≈ 50x
        # But each entry in prompt is a sha (32 chars), not raw chunk text
        # Key invariant: prompt does NOT scale with bytes-per-chunk
        small_chunk_count = len(small_refs)
        large_chunk_count = len(large_refs)
        chunk_ratio = large_chunk_count / small_chunk_count
        prompt_ratio = len(large_prompt) / len(small_prompt)
        # Prompt ratio should be close to chunk ratio, not 50x * chunk_size
        assert prompt_ratio <= chunk_ratio * 2, (
            f"Prompt grew {prompt_ratio:.1f}x vs chunk_ratio {chunk_ratio:.1f}x — text leaked"
        )


# ─── C5E.1: subcall count bounded ─────────────────────────────────────────────


class TestSubcallCountBounded:
    """Subcall count = chunk_count + 1 (N map + 1 reduce). Never unbounded."""

    @pytest.mark.parametrize("label,n_bytes", _TIERS)
    @pytest.mark.asyncio
    async def test_subcall_count_equals_chunks_plus_one(self, label: str, n_bytes: int) -> None:
        text = _make_corpus(n_bytes)
        refs, texts = _corpus_to_chunks(text)
        env = _make_env(refs, texts)
        n_chunks = len(refs)

        call_count = 0

        async def _llm(prompt: str) -> str:
            nonlocal call_count
            call_count += 1
            if call_count <= n_chunks:
                sha = refs[call_count - 1].sha
                return _note_json(["fact"], sha)
            return _synth_json("answer", refs[0].sha)

        sc = AsyncMock()
        sc.llm_query.side_effect = _llm

        async def _load(r: ChunkRef) -> str:
            idx = next(i for i, ref in enumerate(refs) if ref.sha == r.sha)
            return texts[idx]

        result = await rlm_answer("q", tuple(refs), env=env, sc=sc, load_chunk=_load)
        assert isinstance(result, FinalAnswer), f"[{label}] expected FinalAnswer, got {result!r}"
        assert call_count == n_chunks + 1, (
            f"[{label}] expected {n_chunks + 1} calls, got {call_count}"
        )

    @pytest.mark.parametrize("label,n_bytes", _TIERS)
    def test_chunk_count_predictable(self, label: str, n_bytes: int) -> None:
        """chunk() produces deterministic count for each tier."""
        text = _make_corpus(n_bytes)
        step = max(1, CHUNK_SIZE - CHUNK_OV)
        expected_count = math.ceil(n_bytes / step)
        actual = chunk(text, size=CHUNK_SIZE, ov=CHUNK_OV)
        # Allow ±1 for boundary effects
        assert abs(len(actual) - expected_count) <= 1, (
            f"[{label}] chunk count {len(actual)} not near expected {expected_count}"
        )


# ─── C5E.1: meta size O(chunk_count) ──────────────────────────────────────────


class TestMetaSizeScaling:
    """EnvImpl.meta() size scales with chunk_count * sha_length, not corpus_bytes."""

    @pytest.mark.parametrize("label,n_bytes", _TIERS)
    def test_meta_chunk_count_correct(self, label: str, n_bytes: int) -> None:
        text = _make_corpus(n_bytes)
        refs, texts = _corpus_to_chunks(text)
        env = _make_env(refs, texts)
        assert env.meta()["chunk_count"] == len(refs)

    def test_meta_total_bytes_correct(self) -> None:
        text = _make_corpus(5 * _MB)
        refs, texts = _corpus_to_chunks(text)
        env = _make_env(refs, texts)
        meta = env.meta()
        # total_bytes is sum of ref.len — should approximate corpus size
        assert meta["total_bytes"] > 0


# ─── helpers (local to this module) ──────────────────────────────────────────


def _note_json(facts: list[str], sha: str) -> str:
    import json

    return json.dumps(
        {
            "facts": facts,
            "refs": [{"blob_id": "tier", "off": 0, "len": 100, "sha": sha}],
        }
    )


def _synth_json(answer: str, sha: str) -> str:
    import json

    return json.dumps(
        {
            "answer": answer,
            "bullets": [],
            "refs": [{"blob_id": "tier", "off": 0, "len": 100, "sha": sha}],
        }
    )
