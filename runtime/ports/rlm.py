"""C5 RLM runtime ports: EnvPort, SubcallPort, RetrievePort, SummaryCachePort.

RLM usecases depend solely on these protocols — no infra imports allowed here.
EnvPort: externalized context store; model sees metadata+bounded excerpts only.
SubcallPort: typed llm_query seam for map/reduce subcalls.
RetrievePort: ranked retrieval of ChunkRefs for a query (C5C.3).
SummaryCachePort: hash-keyed summary cache with get-or-put semantics (C5B.4).
"""

from __future__ import annotations

from collections.abc import Callable, Coroutine
from typing import Any, Protocol

from contracts.chunk import ChunkRef
from contracts.errors import Err


class EnvPort(Protocol):
    """Externalized context environment. Keeps model root prompt O(1) in corpus size."""

    def meta(self) -> dict[str, Any]:
        """Return corpus metadata: chunk count, doc ids, total bytes, etc."""
        ...

    def peek(self, i: int, n: int = 200) -> str:
        """Return first n chars of chunk i (cheap orientation). Bounded."""
        ...

    def slice(self, i: int, a: int, b: int) -> str:
        """Return chars [a:b] of chunk i. Bounded by chunker size cap."""
        ...


class SubcallPort(Protocol):
    """Typed model subcall seam for RLM map/reduce steps."""

    async def llm_query(self, prompt: str) -> str:
        """Issue a bounded model call; return raw text response."""
        ...


class RetrievePort(Protocol):
    """Ranked retrieval of ChunkRefs for a natural-language query (C5C.3).

    Infra adapter: DocIndexRepo.search_refs implements this.
    Deterministic: same query+corpus → same ordered ChunkRef list.
    """

    async def retrieve_refs(self, query: str, k: int = 10) -> list[ChunkRef] | Err:
        """Return up to k ranked ChunkRefs for query. Stable ordering guaranteed."""
        ...


class SummaryCachePort(Protocol):
    """Hash-keyed summary cache: get-or-put semantics (C5B.4).

    Infra adapter: DocIndexRepo.get_or_make_summary implements this.
    Second call with same (doc_id, ref) never recomputes — cache hit path.
    """

    async def get_or_make_summary(
        self,
        doc_id: str,
        ref: ChunkRef,
        make: Callable[[], Coroutine[Any, Any, str]],
    ) -> str | Err:
        """Return cached summary or call make() and cache result."""
        ...
