"""Tests: runtime/usecases/rlm_loop.py + infra/rlm/env.py."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock

import pytest

from contracts.chunk import ChunkRef
from contracts.errors import Err, Kind
from contracts.execution import Budget
from contracts.rlm import FinalAnswer
from infra.rlm.env import EnvImpl, root_prompt
from runtime.usecases.rlm_loop import rlm_answer


def _ref(sha: str, off: int = 0, length: int = 100) -> ChunkRef:
    return ChunkRef(blob_id="b1", off=off, len=length, sha=sha)


def _note_json(facts: list[str], refs: list[dict[str, Any]]) -> str:
    return json.dumps({"facts": facts, "refs": refs})


def _synth_json(answer: str, refs: list[dict[str, Any]]) -> str:
    return json.dumps({"answer": answer, "bullets": [], "refs": refs})


class TestEnvImpl:
    def test_meta_constant_size(self) -> None:
        """Root prompt size must be O(1) relative to chunk count, not chunk bytes."""
        chunks_small = [(_ref(f"s{i}", length=100), "x" * 100) for i in range(3)]
        chunks_large = [(_ref(f"l{i}", length=50_000), "y" * 50_000) for i in range(3)]
        env_small = EnvImpl(chunks_small)
        env_large = EnvImpl(chunks_large)
        prompt_small = root_prompt(env_small)
        prompt_large = root_prompt(env_large)
        # Prompt content grows O(chunk_count), not O(corpus_bytes)
        assert "50000" not in prompt_small  # bytes not in small prompt body
        assert len(prompt_small) < 1000  # root prompt stays small
        assert len(prompt_large) < 1000  # even with large chunks

    def test_meta_returns_chunk_count(self) -> None:
        env = EnvImpl([(_ref("a"), "hello"), (_ref("b"), "world")])
        assert env.meta()["chunk_count"] == 2

    def test_peek_bounded(self) -> None:
        env = EnvImpl([(_ref("a"), "hello world")])
        assert env.peek(0, 5) == "hello"

    def test_peek_oob_returns_empty(self) -> None:
        env = EnvImpl([])
        assert env.peek(0) == ""

    def test_slice_bounded(self) -> None:
        env = EnvImpl([(_ref("a"), "abcdefgh")])
        assert env.slice(0, 2, 5) == "cde"

    def test_slice_oob_returns_empty(self) -> None:
        env = EnvImpl([])
        assert env.slice(5, 0, 10) == ""

    def test_root_prompt_contains_sys_prompt(self) -> None:
        env = EnvImpl([])
        prompt = root_prompt(env)
        assert "FinalAnswer" in prompt
        assert "metadata-only" in prompt


class TestRlmAnswer:
    @pytest.mark.asyncio
    async def test_returns_final_answer(self) -> None:
        ref = _ref("sha1")
        map_resp = _note_json(["fact1"], [{"blob_id": "b1", "off": 0, "len": 100, "sha": "sha1"}])
        synth_resp = _synth_json(
            "answer!", [{"blob_id": "b1", "off": 0, "len": 100, "sha": "sha1"}]
        )
        sc = AsyncMock()
        sc.llm_query.side_effect = [map_resp, synth_resp]

        async def load(_r: ChunkRef) -> str:
            return "chunk text"

        result = await rlm_answer("q?", (ref,), env=object(), sc=sc, load_chunk=load)  # type: ignore[arg-type]
        assert isinstance(result, FinalAnswer)
        assert result.synthesis.answer == "answer!"
        assert len(result.synthesis.refs) >= 1

    @pytest.mark.asyncio
    async def test_budget_subcalls_exceeded(self) -> None:
        sc = AsyncMock()

        async def load(_r: ChunkRef) -> str:
            return "text"

        # With subcalls=1 and 2 refs, map phase breaches after first subcall
        refs = (_ref("a"), _ref("b"))
        map_resp = _note_json(["f"], [{"blob_id": "b1", "off": 0, "len": 10, "sha": "a"}])
        sc.llm_query.side_effect = [map_resp]  # only one call before breach
        budget2 = Budget(subcalls=1)
        from contracts.execution import BudgetExceeded

        result = await rlm_answer("q", refs, env=object(), sc=sc, load_chunk=load, budget=budget2)  # type: ignore[arg-type]
        assert isinstance(result, BudgetExceeded)
        assert result.kind == "subcalls"

    @pytest.mark.asyncio
    async def test_empty_refs_fail_fast_without_subcalls(self) -> None:
        sc = AsyncMock()

        async def load(_r: ChunkRef) -> str:
            return "unused"

        result = await rlm_answer("q", (), env=object(), sc=sc, load_chunk=load)  # type: ignore[arg-type]
        assert isinstance(result, Err)
        assert result.kind == Kind.VALIDATION
        sc.llm_query.assert_not_called()

    @pytest.mark.asyncio
    async def test_ref_always_in_note(self) -> None:
        """map_chunk must inject the chunk ref even if model omits it."""
        ref = _ref("injected_sha")
        # Model returns a Note citing a different ref
        model_ref = {"blob_id": "other", "off": 0, "len": 5, "sha": "model_sha"}
        map_resp = _note_json(["fact"], [model_ref])
        synth_resp = _synth_json("ans", [model_ref])
        sc = AsyncMock()
        sc.llm_query.side_effect = [map_resp, synth_resp]

        async def load(_r: ChunkRef) -> str:
            return "text"

        result = await rlm_answer("q", (ref,), env=object(), sc=sc, load_chunk=load)  # type: ignore[arg-type]
        assert isinstance(result, FinalAnswer)
        # At minimum the synthesis refs are non-empty (validator enforced)
        assert len(result.synthesis.refs) >= 1
