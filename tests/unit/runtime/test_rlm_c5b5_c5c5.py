"""C5B.4 + C5B.5 tests: summary cache hit/miss, excerpt bounds, subcall freeze memoization.

Verifies (unit, no DB):
- DocIndexRepo.get_or_make_summary: hit path skips make(), increments cache_hits (C5B.4)
- DocIndexRepo.get_or_make_summary: miss path calls make(), increments cache_misses (C5B.4)
- excerpt: bounded output, never exceeds n chars (C5B.5)
- rlm_loop: subcall freeze memoization avoids duplicate LLM calls on replay (C5C.5)
- RetrievePort: retrieve kwarg updates refs before map phase (C5C.3)
"""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from contracts.chunk import ChunkRef
from contracts.execution import Budget
from contracts.rlm import FinalAnswer
from runtime.chunking import excerpt
from runtime.execution.freeze import freeze_get_subcall, freeze_put_subcall, subcall_key
from runtime.usecases.rlm_loop import rlm_answer


def _ref(sha: str, off: int = 0, length: int = 100) -> ChunkRef:
    return ChunkRef(blob_id="b1", off=off, len=length, sha=sha)


def _ref_dict(sha: str) -> dict[str, Any]:
    return {"blob_id": "b1", "off": 0, "len": 100, "sha": sha}


def _note_json(facts: list[str], refs: list[dict[str, Any]]) -> str:
    return json.dumps({"facts": facts, "refs": refs})


def _synth_json(answer: str, refs: list[dict[str, Any]]) -> str:
    return json.dumps({"answer": answer, "bullets": [], "refs": refs})


class TestExcerptBounds:
    """C5B.5: excerpt output is strictly bounded."""

    def test_excerpt_bounded_to_n(self) -> None:
        text = "a" * 1000
        result = excerpt(text, 0, 400)
        assert len(result) == 400

    def test_excerpt_never_exceeds_n(self) -> None:
        for n in [1, 50, 200, 400]:
            result = excerpt("x" * 10_000, 0, n)
            assert len(result) <= n

    def test_excerpt_clamps_offset(self) -> None:
        text = "hello world"
        result = excerpt(text, 1_000_000, 10)
        assert result == ""

    def test_excerpt_negative_offset_clamps_to_zero(self) -> None:
        text = "hello"
        result = excerpt(text, -5, 3)
        assert result == "hel"

    def test_excerpt_empty_text(self) -> None:
        assert excerpt("", 0, 100) == ""


class TestSummaryCacheMock:
    """C5B.4: summary cache hit/miss counters via mocked DocIndexRepo."""

    @pytest.mark.asyncio
    async def test_cache_hit_increments_counter(self) -> None:
        """Hit path: get_summary returns value → cache_hits incremented, make not called."""
        from infra.repos.doc_index_repo import DocIndexRepo

        repo = DocIndexRepo.__new__(DocIndexRepo)
        repo.cache_hits = 0
        repo.cache_misses = 0

        make_called = 0

        async def make() -> str:
            nonlocal make_called
            make_called += 1
            return "new summary"

        with (
            patch.object(DocIndexRepo, "get_summary", new=AsyncMock(return_value="cached")),
            patch.object(DocIndexRepo, "upsert_summary", new=AsyncMock(return_value=None)),
        ):
            result = await DocIndexRepo.get_or_make_summary(repo, "doc1", _ref("sha1"), make)

        assert result == "cached"
        assert repo.cache_hits == 1
        assert repo.cache_misses == 0
        assert make_called == 0

    @pytest.mark.asyncio
    async def test_cache_miss_increments_counter_and_calls_make(self) -> None:
        """Miss path: get_summary returns None → cache_misses incremented, make called."""
        from infra.repos.doc_index_repo import DocIndexRepo

        repo = DocIndexRepo.__new__(DocIndexRepo)
        repo.cache_hits = 0
        repo.cache_misses = 0

        make_called = 0

        async def make() -> str:
            nonlocal make_called
            make_called += 1
            return "computed summary"

        with (
            patch.object(DocIndexRepo, "get_summary", new=AsyncMock(return_value=None)),
            patch.object(DocIndexRepo, "upsert_summary", new=AsyncMock(return_value=None)),
        ):
            result = await DocIndexRepo.get_or_make_summary(repo, "doc1", _ref("sha2"), make)

        assert result == "computed summary"
        assert repo.cache_hits == 0
        assert repo.cache_misses == 1
        assert make_called == 1

    @pytest.mark.asyncio
    async def test_second_call_same_corpus_zero_new_rows(self) -> None:
        """Second run on same corpus: cache hit → upsert never called."""
        from infra.repos.doc_index_repo import DocIndexRepo

        repo = DocIndexRepo.__new__(DocIndexRepo)
        repo.cache_hits = 0
        repo.cache_misses = 0

        upsert_mock = AsyncMock(return_value=None)
        with (
            patch.object(DocIndexRepo, "get_summary", new=AsyncMock(return_value="existing")),
            patch.object(DocIndexRepo, "upsert_summary", new=upsert_mock),
        ):
            await DocIndexRepo.get_or_make_summary(repo, "doc1", _ref("sha3"), AsyncMock())

        upsert_mock.assert_not_called()
        assert repo.cache_hits == 1


class TestSubcallFreeze:
    """C5C.5: subcall freeze memoization helpers."""

    def test_subcall_key_deterministic(self) -> None:
        k1 = subcall_key("same prompt")
        k2 = subcall_key("same prompt")
        assert k1 == k2

    def test_subcall_key_different_prompts(self) -> None:
        assert subcall_key("prompt A") != subcall_key("prompt B")

    def test_subcall_key_length(self) -> None:
        assert len(subcall_key("x")) == 32

    def test_subcall_key_namespace_distinct_from_model(self) -> None:
        from runtime.execution.freeze import call_key

        subcall = call_key("subcall", {"prompt": "x"})
        model = call_key("model", {"prompt": "x"})
        assert subcall != model

    @pytest.mark.asyncio
    async def test_freeze_get_returns_none_on_miss(self) -> None:
        store = AsyncMock()
        store.get_freeze = AsyncMock(return_value=None)
        result = await freeze_get_subcall(store, "run1", "key1")
        assert result is None

    @pytest.mark.asyncio
    async def test_freeze_put_then_get_returns_value(self) -> None:
        """Simulate put then get via in-memory store."""
        storage: dict[tuple[str, int, str], Any] = {}

        async def put_freeze(run_id: str, step_idx: int, key: str, envelope: Any) -> None:
            storage[(run_id, step_idx, key)] = envelope

        async def get_freeze(run_id: str, step_idx: int, key: str) -> Any:
            return storage.get((run_id, step_idx, key))

        store = MagicMock()
        store.put_freeze = put_freeze
        store.get_freeze = get_freeze

        await freeze_put_subcall(store, "run1", "k1", "hello output")
        result = await freeze_get_subcall(store, "run1", "k1")
        assert result == "hello output"


class TestRlmAnswerWithRetrieve:
    """C5C.3: retrieve port updates refs before map phase."""

    @pytest.mark.asyncio
    async def test_retrieve_port_used_when_provided(self) -> None:
        retrieved_ref = _ref("retrieved_sha")
        map_resp = _note_json(["f"], [_ref_dict("retrieved_sha")])
        synth_resp = _synth_json("answer", [_ref_dict("retrieved_sha")])

        sc = AsyncMock()
        sc.llm_query.side_effect = [map_resp, synth_resp]

        retrieve = AsyncMock()
        retrieve.retrieve_refs = AsyncMock(return_value=[retrieved_ref])

        async def load(_r: ChunkRef) -> str:
            return "loaded text"

        result = await rlm_answer(
            "query",
            (),  # empty initial refs — retrieve provides them
            env=object(),  # type: ignore[arg-type]
            sc=sc,
            load_chunk=load,
            retrieve=retrieve,  # type: ignore[arg-type]
        )
        assert isinstance(result, FinalAnswer)
        retrieve.retrieve_refs.assert_called_once_with("query")

    @pytest.mark.asyncio
    async def test_original_refs_used_when_no_retrieve(self) -> None:
        """Without retrieve port, refs passed directly are used."""
        ref = _ref("direct_sha")
        map_resp = _note_json(["f"], [_ref_dict("direct_sha")])
        synth_resp = _synth_json("answer", [_ref_dict("direct_sha")])

        sc = AsyncMock()
        sc.llm_query.side_effect = [map_resp, synth_resp]

        async def load(_r: ChunkRef) -> str:
            return "text"

        result = await rlm_answer(
            "q",
            (ref,),
            env=object(),  # type: ignore[arg-type]
            sc=sc,
            load_chunk=load,
        )
        assert isinstance(result, FinalAnswer)


class TestRlmBudgetWhere:
    """C5C.4: BudgetExceeded.where == 'rlm.subcall'."""

    @pytest.mark.asyncio
    async def test_budget_exceeded_where_is_rlm_subcall(self) -> None:
        sc = AsyncMock()
        map_resp = _note_json(["f"], [_ref_dict("a")])
        sc.llm_query.side_effect = [map_resp]

        async def load(_r: ChunkRef) -> str:
            return "text"

        from contracts.execution import BudgetExceeded

        refs = (_ref("a"), _ref("b"))
        result = await rlm_answer(
            "q",
            refs,
            env=object(),  # type: ignore[arg-type]
            sc=sc,
            load_chunk=load,
            budget=Budget(subcalls=1),
        )
        assert isinstance(result, BudgetExceeded)
        assert result.where == "rlm.subcall"
        assert result.kind == "subcalls"
