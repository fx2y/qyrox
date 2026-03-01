"""C5A RLM core loop: retrieve → map → reduce → FinalAnswer.

Terminates ONLY via FinalAnswer (typed) or BudgetExceeded (hard error).
No implicit termination. Provenance enforced via field validators on Note/Synthesis.

Loop discipline (snippet c5s15):
  refs = retrieve(q, env)
  notes = [map_chunk(sc, load(r), r) for r in refs]
  return reduce_notes(sc, notes)
"""

from __future__ import annotations

from contracts.chunk import ChunkRef
from contracts.codec import pack_contract, parse_contract
from contracts.execution import Budget, BudgetExceeded, Usage
from contracts.rlm import (
    FinalAnswer,
    Note,
    Synthesis,
)
from runtime.ports.rlm import EnvPort, SubcallPort

MAP_PROMPT = "Extract task-relevant facts only. Return Note JSON with refs. No uncited claims."
REDUCE_PROMPT = (
    "Synthesize Notes into Synthesis JSON. Dedup facts. Cite refs. Do not invent claims."
)


def _check_budget(used: Usage, limit: Budget, where: str) -> BudgetExceeded | None:
    """Return BudgetExceeded if subcall depth or count exceeded."""
    if limit.depth > 0 and used.depth > limit.depth:
        return BudgetExceeded(kind="depth", limit=limit.depth, used=used.depth, where=where)
    if limit.subcalls > 0 and used.subcalls > limit.subcalls:
        return BudgetExceeded(
            kind="subcalls", limit=limit.subcalls, used=used.subcalls, where=where
        )
    return None


async def map_chunk(
    sc: SubcallPort,
    text: str,
    ref: ChunkRef,
) -> Note:
    """Map one chunk to a Note with provenance. Injects ref into note.refs."""
    raw_str = await sc.llm_query(f"{MAP_PROMPT}\n{text}")
    import json

    raw = json.loads(raw_str)
    note = parse_contract(Note, raw)
    # Ensure chunk ref is present even if model omitted it
    refs_with_self = tuple({r.sha: r for r in (*note.refs, ref)}.values())
    return Note(facts=note.facts, refs=refs_with_self)


async def reduce_notes(
    sc: SubcallPort,
    notes: tuple[Note, ...],
) -> Synthesis:
    """Reduce multiple Notes into a Synthesis. Validates provenance."""
    import json

    packed = json.dumps([pack_contract(n) for n in notes])
    raw_str = await sc.llm_query(f"{REDUCE_PROMPT}\n{packed}")
    raw = json.loads(raw_str)
    return parse_contract(Synthesis, raw)


async def rlm_answer(
    query: str,
    refs: tuple[ChunkRef, ...],
    *,
    env: EnvPort,
    sc: SubcallPort,
    load_chunk: object,  # async (ChunkRef) -> str
    budget: Budget = Budget(),
    used: Usage | None = None,
) -> FinalAnswer | BudgetExceeded:
    """RLM answer loop: retrieve → map → reduce → FinalAnswer.

    Terminates via FinalAnswer (success) or BudgetExceeded (hard error).
    load_chunk: async callable (ChunkRef) -> str; injected for testability.

    Budget guards: depth + subcalls checked before each map/reduce subcall.
    """
    used = used or Usage()

    if breach := _check_budget(used, budget, "rlm.answer"):
        return breach

    # Map phase: one Note per chunk ref
    notes: list[Note] = []
    for ref in refs:
        used = Usage(**{**pack_contract(used), "subcalls": used.subcalls + 1})
        if breach := _check_budget(used, budget, "rlm.map"):
            return breach
        text = await load_chunk(ref)  # type: ignore[operator]
        note = await map_chunk(sc, text, ref)
        notes.append(note)

    # Reduce phase
    used = Usage(**{**pack_contract(used), "subcalls": used.subcalls + 1})
    if breach := _check_budget(used, budget, "rlm.reduce"):
        return breach

    synthesis = await reduce_notes(sc, tuple(notes))
    return FinalAnswer(synthesis=synthesis)
