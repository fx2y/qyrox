"""Tests: runtime/chunking.py — chunk, excerpt, sha16."""

from __future__ import annotations

from runtime.chunking import chunk, excerpt, sha16


class TestChunk:
    def test_empty_returns_empty(self) -> None:
        assert chunk("") == []

    def test_single_chunk_when_text_short(self) -> None:
        result = chunk("hello world", size=20_000, ov=1_000)
        assert len(result) == 1
        assert result[0] == (0, "hello world")

    def test_offset_correct(self) -> None:
        txt = "a" * 1000
        result = chunk(txt, size=400, ov=100)
        # step = 400 - 100 = 300
        assert result[0][0] == 0
        assert result[1][0] == 300
        assert result[2][0] == 600

    def test_overlap_present(self) -> None:
        txt = "x" * 500
        result = chunk(txt, size=200, ov=50)
        # chunk 0: [0, 200], chunk 1: [150, 350]
        assert result[0][1] == txt[0:200]
        assert result[1][1] == txt[150:350]

    def test_deterministic(self) -> None:
        txt = "a" * 10_000
        r1 = chunk(txt, size=1000, ov=100)
        r2 = chunk(txt, size=1000, ov=100)
        assert r1 == r2

    def test_last_chunk_may_be_shorter(self) -> None:
        result = chunk("abcde", size=3, ov=1)
        # step=2: offsets 0, 2, 4
        assert result[-1][1] in ("e", "de", "cde")  # clamps at end


class TestExcerpt:
    def test_basic(self) -> None:
        assert excerpt("hello world", 6, 5) == "world"

    def test_clamps_at_end(self) -> None:
        result = excerpt("hi", 0, 100)
        assert result == "hi"

    def test_negative_off_clamped(self) -> None:
        result = excerpt("hello", -10, 3)
        assert result == "hel"

    def test_off_past_end_returns_empty(self) -> None:
        result = excerpt("hi", 999, 10)
        assert result == ""

    def test_zero_n(self) -> None:
        assert excerpt("hello", 0, 0) == ""


class TestSha16:
    def test_returns_32_hex_chars(self) -> None:
        result = sha16(b"hello")
        assert len(result) == 32
        assert all(c in "0123456789abcdef" for c in result)

    def test_deterministic(self) -> None:
        assert sha16(b"test") == sha16(b"test")

    def test_different_inputs_differ(self) -> None:
        assert sha16(b"a") != sha16(b"b")

    def test_empty_bytes(self) -> None:
        result = sha16(b"")
        assert len(result) == 32
