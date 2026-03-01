"""C5C.1 + C5C.6 tests: rlm_map_reduce pure orchestration units.

Verifies:
- map_chunk extracts facts and injects source ref regardless of model output (C5C.1)
- reduce_notes produces Synthesis with non-empty refs (C5C.1)
- Same frozen inputs → byte-identical synthesis (C5C.6 replay identity)
- Subcall count is bounded and assertable (C5C.6)
"""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock

import pytest

from contracts.chunk import ChunkRef
from contracts.codec import pack_contract
from contracts.rlm import Note, Synthesis
from runtime.usecases.rlm_map_reduce import MAP_PROMPT, REDUCE_PROMPT, map_chunk, reduce_notes


def _ref(sha: str, off: int = 0, length: int = 100) -> ChunkRef:
    return ChunkRef(blob_id="b1", off=off, len=length, sha=sha)


def _note_json(facts: list[str], refs: list[dict[str, Any]]) -> str:
    return json.dumps({"facts": facts, "refs": refs})


def _synth_json(answer: str, refs: list[dict[str, Any]], bullets: list[str] | None = None) -> str:
    return json.dumps({"answer": answer, "bullets": bullets or [], "refs": refs})


def _ref_dict(sha: str) -> dict[str, Any]:
    return {"blob_id": "b1", "off": 0, "len": 100, "sha": sha}


class TestMapChunk:
    @pytest.mark.asyncio
    async def test_extracts_facts(self) -> None:
        ref = _ref("sha1")
        sc = AsyncMock()
        sc.llm_query.return_value = _note_json(["fact A", "fact B"], [_ref_dict("sha1")])
        note = await map_chunk(sc, "chunk text", ref)
        assert isinstance(note, Note)
        assert "fact A" in note.facts
        assert "fact B" in note.facts

    @pytest.mark.asyncio
    async def test_injects_source_ref_when_model_omits(self) -> None:
        """map_chunk MUST inject the source ref even if model output omits it."""
        ref = _ref("injected_sha")
        model_ref = _ref_dict("model_sha")
        sc = AsyncMock()
        sc.llm_query.return_value = _note_json(["fact"], [model_ref])
        note = await map_chunk(sc, "text", ref)
        sha_set = {r.sha for r in note.refs}
        assert "injected_sha" in sha_set

    @pytest.mark.asyncio
    async def test_injects_source_ref_sha_dedup(self) -> None:
        """No duplicate refs when model already cites the source ref."""
        ref = _ref("sha_x")
        sc = AsyncMock()
        sc.llm_query.return_value = _note_json(["f"], [_ref_dict("sha_x")])
        note = await map_chunk(sc, "text", ref)
        shas = [r.sha for r in note.refs]
        assert shas.count("sha_x") == 1  # no duplicate

    @pytest.mark.asyncio
    async def test_prompt_contains_map_prompt(self) -> None:
        ref = _ref("sha2")
        sc = AsyncMock()
        sc.llm_query.return_value = _note_json(["f"], [_ref_dict("sha2")])
        await map_chunk(sc, "text chunk", ref)
        call_arg = sc.llm_query.call_args[0][0]
        assert MAP_PROMPT in call_arg
        assert "text chunk" in call_arg

    @pytest.mark.asyncio
    async def test_exactly_one_llm_call(self) -> None:
        ref = _ref("sha3")
        sc = AsyncMock()
        sc.llm_query.return_value = _note_json(["f"], [_ref_dict("sha3")])
        await map_chunk(sc, "text", ref)
        assert sc.llm_query.call_count == 1


class TestReduceNotes:
    @pytest.mark.asyncio
    async def test_produces_synthesis(self) -> None:
        sc = AsyncMock()
        notes = (
            Note(facts=("f1",), refs=(_ref("a"),)),
            Note(facts=("f2",), refs=(_ref("b"),)),
        )
        sc.llm_query.return_value = _synth_json("answer", [_ref_dict("a")])
        result = await reduce_notes(sc, notes)
        assert isinstance(result, Synthesis)
        assert result.answer == "answer"

    @pytest.mark.asyncio
    async def test_refs_non_empty(self) -> None:
        sc = AsyncMock()
        notes = (Note(facts=("f",), refs=(_ref("sha_r"),)),)
        sc.llm_query.return_value = _synth_json("ans", [_ref_dict("sha_r")])
        result = await reduce_notes(sc, notes)
        assert len(result.refs) >= 1

    @pytest.mark.asyncio
    async def test_prompt_contains_reduce_prompt(self) -> None:
        sc = AsyncMock()
        notes = (Note(facts=("f",), refs=(_ref("r"),)),)
        sc.llm_query.return_value = _synth_json("ans", [_ref_dict("r")])
        await reduce_notes(sc, notes)
        call_arg = sc.llm_query.call_args[0][0]
        assert REDUCE_PROMPT in call_arg

    @pytest.mark.asyncio
    async def test_exactly_one_llm_call(self) -> None:
        sc = AsyncMock()
        notes = (Note(facts=("f",), refs=(_ref("r"),)),)
        sc.llm_query.return_value = _synth_json("ans", [_ref_dict("r")])
        await reduce_notes(sc, notes)
        assert sc.llm_query.call_count == 1


class TestReplayIdentity:
    """C5C.6: same frozen inputs → byte-identical synthesis."""

    @pytest.mark.asyncio
    async def test_byte_identical_synthesis_from_fixed_input(self) -> None:
        """With fixed inputs and fixed model output, pack_contract(synthesis) is idempotent."""
        ref = _ref("stable_sha")
        fixed_synth_resp = _synth_json("deterministic answer", [_ref_dict("stable_sha")])

        async def run_reduce() -> Synthesis:
            sc = AsyncMock()
            notes = (Note(facts=("fact A",), refs=(ref,)),)
            sc.llm_query.return_value = fixed_synth_resp
            return await reduce_notes(sc, notes)

        s1 = await run_reduce()
        s2 = await run_reduce()
        assert pack_contract(s1) == pack_contract(s2)

    @pytest.mark.asyncio
    async def test_byte_identical_note_from_fixed_input(self) -> None:
        ref = _ref("stable_sha2")
        fixed_note_resp = _note_json(["fact"], [_ref_dict("stable_sha2")])

        async def run_map() -> Note:
            sc = AsyncMock()
            sc.llm_query.return_value = fixed_note_resp
            return await map_chunk(sc, "fixed text", ref)

        n1 = await run_map()
        n2 = await run_map()
        assert pack_contract(n1) == pack_contract(n2)


class TestSubcallCount:
    """C5C.6: subcall count bounded and assertable."""

    @pytest.mark.asyncio
    async def test_map_chunk_calls_llm_exactly_once(self) -> None:
        sc = AsyncMock()
        ref = _ref("cnt1")
        sc.llm_query.return_value = _note_json(["f"], [_ref_dict("cnt1")])
        await map_chunk(sc, "text", ref)
        assert sc.llm_query.call_count == 1

    @pytest.mark.asyncio
    async def test_reduce_notes_calls_llm_exactly_once(self) -> None:
        sc = AsyncMock()
        notes = tuple(
            Note(facts=(f"f{i}",), refs=(_ref(f"r{i}"),)) for i in range(5)
        )
        sc.llm_query.return_value = _synth_json("ans", [_ref_dict("r0")])
        await reduce_notes(sc, notes)
        assert sc.llm_query.call_count == 1  # one reduce call regardless of note count
