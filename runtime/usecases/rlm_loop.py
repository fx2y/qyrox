"""C5A/C5C RLM core loop: retrieve → map → reduce → FinalAnswer.

Terminates via FinalAnswer (typed), BudgetExceeded, or validation Err for empty refs.
No implicit termination. Provenance enforced via field validators on Note/Synthesis.

Loop discipline (snippet c5s15):
  refs = retrieve(q) or use provided refs
  notes = [map_chunk(sc, load(r), r) for r in refs]
  return reduce_notes(sc, notes)

C5C.3: RetrievePort wires retrieval into the loop; map subset only.
C5C.4: BudgetExceeded.where='rlm.subcall' on depth/count breach.
C5C.5: Optional freeze_store+run_id memoizes subcall outputs for replay.
"""

from __future__ import annotations

from contracts.chunk import ChunkRef
from contracts.errors import Blame, Err, Kind
from contracts.execution import Budget, BudgetExceeded, Usage
from contracts.rlm import FinalAnswer
from runtime.ports.rlm import EnvPort, RetrievePort, SubcallPort
from runtime.usecases.rlm_map_reduce import map_chunk, reduce_notes

__all__ = ["map_chunk", "reduce_notes", "rlm_answer"]


def _check_budget(used: Usage, limit: Budget) -> BudgetExceeded | None:
    """Return BudgetExceeded(where='rlm.subcall') if subcall depth or count exceeded."""
    if limit.depth > 0 and used.depth > limit.depth:
        return BudgetExceeded(kind="depth", limit=limit.depth, used=used.depth, where="rlm.subcall")
    if limit.subcalls > 0 and used.subcalls > limit.subcalls:
        return BudgetExceeded(
            kind="subcalls", limit=limit.subcalls, used=used.subcalls, where="rlm.subcall"
        )
    return None


async def _map_with_freeze(
    sc: SubcallPort,
    text: str,
    ref: ChunkRef,
    freeze_store: object | None,
    run_id: str,
) -> object:  # Note
    """Map one chunk; memoize output in freeze store if provided (C5C.5)."""
    from runtime.usecases.rlm_map_reduce import map_chunk as _map_chunk

    if freeze_store is None:
        return await _map_chunk(sc, text, ref)

    from contracts.codec import pack_contract, parse_contract
    from contracts.rlm import Note
    from runtime.execution.freeze import freeze_get_subcall, freeze_put_subcall, subcall_key

    # Key includes ref.sha so same chunk → same freeze entry
    key = subcall_key(f"map:{ref.sha}:{text[:64]}")
    cached = await freeze_get_subcall(freeze_store, run_id, key)
    if cached is not None:
        import json

        return parse_contract(Note, json.loads(cached))
    note = await _map_chunk(sc, text, ref)
    import json

    await freeze_put_subcall(freeze_store, run_id, key, json.dumps(pack_contract(note)))
    return note


async def _reduce_with_freeze(
    sc: SubcallPort,
    notes: tuple[object, ...],
    freeze_store: object | None,
    run_id: str,
) -> object:  # Synthesis
    from runtime.usecases.rlm_map_reduce import reduce_notes as _reduce_notes

    if freeze_store is None:
        return await _reduce_notes(sc, notes)  # type: ignore[arg-type]

    import json

    from contracts.codec import pack_contract, parse_contract
    from contracts.rlm import Synthesis
    from runtime.execution.freeze import freeze_get_subcall, freeze_put_subcall, subcall_key

    key = subcall_key(f"reduce:{json.dumps([pack_contract(n) for n in notes], sort_keys=True)}")  # type: ignore[arg-type]
    cached = await freeze_get_subcall(freeze_store, run_id, key)
    if cached is not None:
        return parse_contract(Synthesis, json.loads(cached))
    synthesis = await _reduce_notes(sc, notes)  # type: ignore[arg-type]
    await freeze_put_subcall(freeze_store, run_id, key, json.dumps(pack_contract(synthesis)))
    return synthesis


async def rlm_answer(
    query: str,
    refs: tuple[ChunkRef, ...],
    *,
    env: EnvPort,
    sc: SubcallPort,
    load_chunk: object,  # async (ChunkRef) -> str
    budget: Budget = Budget(),
    used: Usage | None = None,
    retrieve: RetrievePort | None = None,  # C5C.3: optional retrieval seam
    freeze_store: object | None = None,  # C5C.5: optional IoFreezeStore for subcall memoization
    run_id: str = "",
) -> FinalAnswer | BudgetExceeded | Err:
    """RLM answer loop: [retrieve →] map → reduce → FinalAnswer.

    retrieve: if provided, query retrieval system first to get/trim refs (C5C.3).
    freeze_store+run_id: if provided, subcall outputs are memoized for replay (C5C.5).

    Terminates via FinalAnswer (success), BudgetExceeded(where='rlm.subcall') (C5C.4),
    or Err(kind=validation) when refs resolve empty.
    load_chunk: async callable (ChunkRef) -> str; injected for testability.
    """
    from contracts.codec import pack_contract

    used = used or Usage()

    # C5C.3: retrieve refs from index if RetrievePort provided
    if retrieve is not None:
        retrieved = await retrieve.retrieve_refs(query)
        if isinstance(retrieved, Err):
            return retrieved
        if retrieved:
            refs = tuple(retrieved)

    if not refs:
        return Err(
            kind=Kind.VALIDATION,
            retryable=False,
            blame=Blame.USER,
            msg="refs required: rlm_answer needs at least one ChunkRef",
        )

    if breach := _check_budget(used, budget):
        return breach

    # Map phase: one Note per chunk ref
    notes: list[object] = []
    for ref in refs:
        used = Usage(**{**pack_contract(used), "subcalls": used.subcalls + 1})
        if breach := _check_budget(used, budget):
            return breach
        text = await load_chunk(ref)  # type: ignore[operator]
        note = await _map_with_freeze(sc, text, ref, freeze_store, run_id)
        notes.append(note)

    # Reduce phase
    used = Usage(**{**pack_contract(used), "subcalls": used.subcalls + 1})
    if breach := _check_budget(used, budget):
        return breach

    synthesis = await _reduce_with_freeze(sc, tuple(notes), freeze_store, run_id)

    return FinalAnswer(synthesis=synthesis)  # type: ignore[arg-type]
