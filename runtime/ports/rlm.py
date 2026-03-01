"""C5 RLM runtime ports: EnvPort and SubcallPort protocols.

RLM usecases depend solely on these protocols — no infra imports allowed here.
EnvPort: externalized context store; model sees metadata+bounded excerpts only.
SubcallPort: typed llm_query seam for map/reduce subcalls.
"""

from __future__ import annotations

from typing import Any, Protocol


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
