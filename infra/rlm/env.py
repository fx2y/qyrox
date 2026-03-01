"""C5 RLM environment adapter: externalized context + metadata-only prompt builder.

EnvImpl wraps a list of (ChunkRef, text) pairs as the corpus.
Root prompt size is O(1) in corpus size — only metadata injected, never raw chunk text.
Implements runtime/ports/rlm.EnvPort.
"""

from __future__ import annotations

from typing import Any

from contracts.chunk import ChunkRef
from contracts.rlm import RLM_SYS_PROMPT


class EnvImpl:
    """Corpus environment adapter. Fulfills EnvPort protocol.

    chunks: ordered list of (ref, text) pairs loaded from ArtifactStore.
    All heavy text is kept here; only bounded excerpts escape to model.
    """

    def __init__(self, chunks: list[tuple[ChunkRef, str]]) -> None:
        self._chunks = chunks

    def meta(self) -> dict[str, Any]:
        """Return corpus metadata dict. Size is O(1) in corpus bytes."""
        return {
            "chunk_count": len(self._chunks),
            "chunk_ids": [ref.sha for ref, _ in self._chunks],
            "total_bytes": sum(ref.len for ref, _ in self._chunks),
        }

    def peek(self, i: int, n: int = 200) -> str:
        """Return first n chars of chunk i. Bounded; safe for prompt injection."""
        if i < 0 or i >= len(self._chunks):
            return ""
        _, text = self._chunks[i]
        return text[:n]

    def slice(self, i: int, a: int, b: int) -> str:
        """Return chars [a:b] of chunk i. Bounded by caller-supplied range."""
        if i < 0 or i >= len(self._chunks):
            return ""
        _, text = self._chunks[i]
        return text[a:b]


def root_prompt(env: EnvImpl) -> str:
    """Build metadata-only root prompt. Size is O(1) in corpus bytes.

    Never injects raw chunk text — only metadata dict and usage instructions.
    """
    meta = env.meta()
    meta_str = (
        f"chunks={meta['chunk_count']} total_bytes={meta['total_bytes']} ids={meta['chunk_ids']}"
    )
    return f"{RLM_SYS_PROMPT}\n\nContext metadata: {meta_str}"
