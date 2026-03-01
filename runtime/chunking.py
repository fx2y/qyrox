"""C5 chunking utilities: pure text splitting and excerpt helpers.

All functions are pure — no I/O, no imports from infra/contracts.
chunk: overlap sliding-window splitter (snippet c5s05).
excerpt: bounded view into raw text at offset (snippet c5s06).
sha16: blake2b-16 hex digest for stable dedup keys (snippet c5s07).
"""

from __future__ import annotations

import hashlib


def chunk(txt: str, size: int = 20_000, ov: int = 1_000) -> list[tuple[int, str]]:
    """Split txt into overlapping windows of `size` chars with `ov` char overlap.

    Returns list of (offset, text) pairs. Offsets are byte positions in txt.
    Deterministic: same input → same splits. Stable across processes.

    Args:
        txt: source text
        size: window size in chars (default 20_000)
        ov: overlap in chars (default 1_000); must be < size

    Returns:
        [(offset, slice_text), ...] — offset is char index into txt
    """
    if not txt:
        return []
    step = max(1, size - ov)
    return [(i, txt[i : i + size]) for i in range(0, len(txt), step)]


def excerpt(txt: str, off: int, n: int = 400) -> str:
    """Return bounded excerpt of txt starting at char offset off, length n.

    Safe: clamps to [0, len(txt)]. Never raises on out-of-range inputs.
    """
    off = max(0, min(off, len(txt)))
    return txt[off : off + n]


def sha16(b: bytes) -> str:
    """Return blake2b-16 hex digest of b. Stable dedup key for chunk storage."""
    return hashlib.blake2b(b, digest_size=16).hexdigest()
