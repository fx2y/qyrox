"""Tests: C5 RLM + chunk contracts — ChunkRef, Chunk, Note, Synthesis, FinalAnswer."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from contracts.chunk import Chunk, ChunkRef
from contracts.codec import pack_contract, parse_contract
from contracts.rlm import FinalAnswer, Note, Synthesis


def _ref(sha: str = "abc123") -> ChunkRef:
    return ChunkRef(blob_id="b1", off=0, len=100, sha=sha)


class TestChunkRef:
    def test_roundtrip(self) -> None:
        r = _ref()
        r2 = parse_contract(ChunkRef, pack_contract(r))
        assert r2 == r

    def test_frozen(self) -> None:
        r = _ref()
        with pytest.raises((TypeError, ValidationError)):
            r.sha = "changed"  # type: ignore[misc]

    def test_extra_forbid(self) -> None:
        with pytest.raises(ValidationError):
            ChunkRef(blob_id="b", off=0, len=10, sha="s", extra_field=1)  # type: ignore[call-arg]


class TestChunk:
    def test_roundtrip(self) -> None:
        c = Chunk(ref=_ref(), text="hello world")
        c2 = parse_contract(Chunk, pack_contract(c))
        assert c2.ref.sha == "abc123"
        assert c2.text == "hello world"


class TestNote:
    def test_roundtrip(self) -> None:
        n = Note(facts=("fact1",), refs=(_ref(),))
        n2 = parse_contract(Note, pack_contract(n))
        assert n2 == n

    def test_refs_non_empty_enforced(self) -> None:
        with pytest.raises(ValidationError, match="refs required"):
            Note(facts=("fact",), refs=())

    def test_empty_facts_allowed(self) -> None:
        # facts can be empty; only refs are required
        n = Note(facts=(), refs=(_ref(),))
        assert n.facts == ()


class TestSynthesis:
    def test_roundtrip(self) -> None:
        s = Synthesis(answer="ans", bullets=("b1",), refs=(_ref(),))
        s2 = parse_contract(Synthesis, pack_contract(s))
        assert s2 == s

    def test_refs_non_empty_enforced(self) -> None:
        with pytest.raises(ValidationError, match="refs required"):
            Synthesis(answer="ans", bullets=(), refs=())

    def test_multiple_refs(self) -> None:
        refs = (_ref("a"), _ref("b"), _ref("c"))
        s = Synthesis(answer="multi", bullets=(), refs=refs)
        assert len(s.refs) == 3


class TestFinalAnswer:
    def test_roundtrip(self) -> None:
        s = Synthesis(answer="done", bullets=(), refs=(_ref(),))
        fa = FinalAnswer(synthesis=s)
        fa2 = parse_contract(FinalAnswer, pack_contract(fa))
        assert fa2.synthesis.answer == "done"

    def test_synthesis_provenance_propagated(self) -> None:
        s = Synthesis(answer="x", bullets=("b",), refs=(_ref("sha1"),))
        fa = FinalAnswer(synthesis=s)
        assert fa.synthesis.refs[0].sha == "sha1"
