"""C5 RLM contracts: Note, Synthesis, FinalAnswer for map/reduce provenance loop.

All outputs require non-empty refs — uncited claims fail validation.
FinalAnswer is the ONLY valid termination signal for the RLM loop.
"""

from __future__ import annotations

from pydantic import field_validator

from contracts.base import ContractModel
from contracts.chunk import ChunkRef

NOTE_ID = "rlm.note"
NOTE_V = 1

SYNTHESIS_ID = "rlm.synthesis"
SYNTHESIS_V = 1

FINAL_ANSWER_ID = "rlm.final_answer"
FINAL_ANSWER_V = 1

RLM_SYS_PROMPT = "Use env.meta/peek/slice; keep root context metadata-only; finish via FinalAnswer."


class Note(ContractModel):
    """Task-relevant facts extracted from one chunk. Every fact must be cited."""

    facts: tuple[str, ...]
    refs: tuple[ChunkRef, ...]

    @field_validator("refs")
    @classmethod
    def _refs_non_empty(cls, v: tuple[ChunkRef, ...]) -> tuple[ChunkRef, ...]:
        if not v:
            raise ValueError("refs required: every Note must cite at least one ChunkRef")
        return v


class Synthesis(ContractModel):
    """Reduced answer over multiple Notes. Every claim must have provenance."""

    answer: str
    bullets: tuple[str, ...]
    refs: tuple[ChunkRef, ...]

    @field_validator("refs")
    @classmethod
    def _refs_non_empty(cls, v: tuple[ChunkRef, ...]) -> tuple[ChunkRef, ...]:
        if not v:
            raise ValueError("refs required: Synthesis must cite at least one ChunkRef")
        return v


class FinalAnswer(ContractModel):
    """Typed termination signal for the RLM loop.

    Loop exits ONLY when model emits a FinalAnswer.
    synthesis carries the full provenance-backed result.
    """

    synthesis: Synthesis
