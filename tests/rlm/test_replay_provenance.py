"""C5E.2: Replay identity with provenance.

Verifies:
- freeze->replay with same inputs produces byte-identical synthesis (pack_contract equality).
- ChunkRef sets are equal across live and replayed runs.
- Freeze store memoization prevents re-computation (zero LLM calls on replay).
- Provenance chain: Note.refs → Synthesis.refs → FinalAnswer.synthesis.refs are stable.

No DB; no live model calls. All I/O is mocked and deterministic.

Markers: rlm
"""

from __future__ import annotations

import json
from typing import Any, cast
from unittest.mock import AsyncMock

import pytest

from contracts.chunk import ChunkRef
from contracts.codec import pack_contract
from contracts.rlm import FinalAnswer, Note, Synthesis
from runtime.chunking import sha16
from runtime.usecases.rlm_loop import EnvPort, rlm_answer
from runtime.usecases.rlm_map_reduce import map_chunk, reduce_notes

pytestmark = pytest.mark.rlm

# ─── shared corpus ────────────────────────────────────────────────────────────

_FIXED_CHUNKS = [
    ("chunk alpha text about architecture and contracts", sha16(b"chunk_alpha")),
    ("chunk beta text about provenance and retrieval", sha16(b"chunk_beta")),
    ("chunk gamma text about replay and determinism", sha16(b"chunk_gamma")),
]


def _ref(sha: str, idx: int = 0) -> ChunkRef:
    return ChunkRef(blob_id="replay_blob", off=idx * 100, len=100, sha=sha)


def _ref_dict(sha: str) -> dict[str, Any]:
    return {"blob_id": "replay_blob", "off": 0, "len": 100, "sha": sha}


def _note_json(facts: list[str], sha: str) -> str:
    return json.dumps({"facts": facts, "refs": [_ref_dict(sha)]})


def _synth_json(answer: str, shas: list[str]) -> str:
    return json.dumps(
        {
            "answer": answer,
            "bullets": [],
            "refs": [_ref_dict(s) for s in shas],
        }
    )


FIXED_ANSWER = "Replay-identical synthesis: architecture contracts enforce provenance."
FIXED_SHAS = [sha16(b"chunk_alpha"), sha16(b"chunk_beta"), sha16(b"chunk_gamma")]


def _make_refs() -> tuple[ChunkRef, ...]:
    return tuple(_ref(sha, i) for i, (_, sha) in enumerate(_FIXED_CHUNKS))


def _make_texts() -> dict[str, str]:
    return {sha: text for text, sha in _FIXED_CHUNKS}


# ─── C5E.2: byte-identical synthesis replay ───────────────────────────────────


class TestReplayIdentity:
    """Frozen inputs → identical synthesis pack_contract on replay."""

    @pytest.mark.asyncio
    async def test_map_chunk_byte_identical_replay(self) -> None:
        """map_chunk with fixed model output → identical Note on two runs."""
        text, sha = _FIXED_CHUNKS[0]
        ref = _ref(sha)
        fixed_resp = _note_json(["fact alpha", "fact beta"], sha)

        async def _run() -> Note:
            sc = AsyncMock()
            sc.llm_query.return_value = fixed_resp
            return await map_chunk(sc, text, ref)

        n1 = await _run()
        n2 = await _run()
        assert pack_contract(n1) == pack_contract(n2), (
            "map_chunk: identical inputs must produce byte-identical Note"
        )

    @pytest.mark.asyncio
    async def test_reduce_notes_byte_identical_replay(self) -> None:
        """reduce_notes with fixed notes + fixed model → identical Synthesis."""
        notes = tuple(
            Note(facts=(f"fact {sha[:8]}",), refs=(_ref(sha, i),))
            for i, (_, sha) in enumerate(_FIXED_CHUNKS)
        )
        fixed_resp = _synth_json(FIXED_ANSWER, FIXED_SHAS[:2])

        async def _run() -> Synthesis:
            sc = AsyncMock()
            sc.llm_query.return_value = fixed_resp
            return await reduce_notes(sc, notes)

        s1 = await _run()
        s2 = await _run()
        assert pack_contract(s1) == pack_contract(s2), (
            "reduce_notes: identical inputs must produce byte-identical Synthesis"
        )

    @pytest.mark.asyncio
    async def test_full_rlm_answer_replay_identical(self) -> None:
        """Full rlm_answer loop: frozen inputs → identical FinalAnswer pack."""
        refs = _make_refs()
        texts = _make_texts()

        def _make_sc() -> AsyncMock:
            responses = []
            for i, (_, sha) in enumerate(_FIXED_CHUNKS):
                responses.append(_note_json([f"fact {i}"], sha))
            responses.append(_synth_json(FIXED_ANSWER, FIXED_SHAS[:2]))

            sc = AsyncMock()
            idx = 0

            async def _llm(prompt: str) -> str:
                nonlocal idx
                r = responses[idx]
                idx += 1
                return r

            sc.llm_query.side_effect = _llm
            return sc

        async def _load(r: ChunkRef) -> str:
            return texts[r.sha]

        result1 = await rlm_answer("q", refs, env=object(), sc=_make_sc(), load_chunk=_load)  # type: ignore[arg-type]
        result2 = await rlm_answer("q", refs, env=object(), sc=_make_sc(), load_chunk=_load)  # type: ignore[arg-type]

        assert isinstance(result1, FinalAnswer)
        assert isinstance(result2, FinalAnswer)
        assert pack_contract(result1) == pack_contract(result2), (
            "Full rlm_answer: identical frozen inputs must yield byte-identical FinalAnswer"
        )


# ─── C5E.2: ChunkRef equality across live and replay ─────────────────────────


class TestChunkRefEquality:
    """ChunkRef sets must be identical across live and replayed runs."""

    @pytest.mark.asyncio
    async def test_note_refs_contain_source_sha(self) -> None:
        """map_chunk always injects source ChunkRef regardless of model refs."""
        text, sha = _FIXED_CHUNKS[0]
        ref = _ref(sha)
        # Model cites a DIFFERENT sha; map_chunk must still inject source
        other_sha = sha16(b"other_chunk")
        sc = AsyncMock()
        sc.llm_query.return_value = _note_json(["f"], other_sha)
        note = await map_chunk(sc, text, ref)
        assert any(r.sha == sha for r in note.refs), (
            "source ChunkRef.sha must always appear in Note.refs"
        )

    @pytest.mark.asyncio
    async def test_synthesis_refs_non_empty(self) -> None:
        """Synthesis.refs is never empty — provenance always present."""
        notes = (Note(facts=("f",), refs=(_ref(FIXED_SHAS[0]),)),)
        sc = AsyncMock()
        sc.llm_query.return_value = _synth_json(FIXED_ANSWER, [FIXED_SHAS[0]])
        syn = await reduce_notes(sc, notes)
        assert len(syn.refs) >= 1

    def test_chunk_ref_pack_stable(self) -> None:
        """ChunkRef pack_contract is deterministic."""
        ref = _ref(FIXED_SHAS[0])
        assert pack_contract(ref) == pack_contract(ref)

    @pytest.mark.asyncio
    async def test_chunkref_sets_identical_across_replays(self) -> None:
        """Note.refs sha set is identical on two runs with same input."""
        text, sha = _FIXED_CHUNKS[0]
        ref = _ref(sha)
        fixed = _note_json(["fact"], sha)

        async def _run() -> frozenset[str]:
            sc = AsyncMock()
            sc.llm_query.return_value = fixed
            note = await map_chunk(sc, text, ref)
            return frozenset(r.sha for r in note.refs)

        shas1 = await _run()
        shas2 = await _run()
        assert shas1 == shas2, "ChunkRef sha sets must be identical across replays"


# ─── C5E.2: freeze store memoization prevents re-computation ─────────────────


class TestFreezeStoreMemoization:
    """With freeze_store, subcall outputs are memoized → zero LLM calls on replay."""

    @pytest.mark.asyncio
    async def test_second_run_hits_freeze_store(self) -> None:
        """With freeze_store, replay does not call llm_query again."""
        refs = _make_refs()
        texts = _make_texts()

        # In-memory freeze store
        storage: dict[tuple[str, int, str], Any] = {}

        class FreezeStore:
            async def put_freeze(self, run_id: str, step_idx: int, key: str, envelope: Any) -> None:
                storage[(run_id, step_idx, key)] = envelope

            async def get_freeze(self, run_id: str, step_idx: int, key: str) -> Any:
                return storage.get((run_id, step_idx, key))

        store = FreezeStore()
        responses: list[str] = []
        for i, (_, sha) in enumerate(_FIXED_CHUNKS):
            responses.append(_note_json([f"fact {i}"], sha))
        responses.append(_synth_json(FIXED_ANSWER, FIXED_SHAS[:2]))

        call_count = 0

        async def _load(r: ChunkRef) -> str:
            return texts[r.sha]

        # First run: fills freeze store
        idx = 0

        async def _llm1(prompt: str) -> str:
            nonlocal idx, call_count
            call_count += 1
            r = responses[idx % len(responses)]
            idx += 1
            return r

        sc1 = AsyncMock()
        sc1.llm_query.side_effect = _llm1

        result1 = await rlm_answer(
            "q",
            refs,
            env=cast(EnvPort, object()),
            sc=sc1,
            load_chunk=_load,  # type: ignore[arg-type]
            freeze_store=store,
            run_id="replay-run-1",
        )

        # Second run: same run_id → all cache hits → zero LLM calls
        call_count = 0
        sc2 = AsyncMock()

        async def _llm2(prompt: str) -> str:
            nonlocal call_count
            call_count += 1
            return responses[0]  # shouldn't be called

        sc2.llm_query.side_effect = _llm2

        result2 = await rlm_answer(
            "q",
            refs,
            env=cast(EnvPort, object()),
            sc=sc2,
            load_chunk=_load,  # type: ignore[arg-type]
            freeze_store=store,
            run_id="replay-run-1",
        )
        assert call_count == 0, (
            f"Replay must hit freeze cache; got {call_count} llm_query calls (expected 0)"
        )
        assert isinstance(result1, FinalAnswer)
        assert isinstance(result2, FinalAnswer)
        assert pack_contract(result1) == pack_contract(result2), (
            "Freeze-replayed FinalAnswer must be byte-identical to live run"
        )
