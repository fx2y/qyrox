"""C5C.1 RLM map/reduce pure orchestration units.

Independently testable; no infra imports.
map_chunk: extract facts from one chunk, inject chunk ref for provenance.
reduce_notes: synthesize notes into Synthesis, validate provenance.
"""

from __future__ import annotations

import json

from contracts.chunk import ChunkRef
from contracts.codec import pack_contract, parse_contract
from contracts.rlm import Note, Synthesis
from runtime.ports.rlm import SubcallPort

MAP_PROMPT = "Extract task-relevant facts only. Return Note JSON with refs. No uncited claims."
REDUCE_PROMPT = (
    "Synthesize Notes into Synthesis JSON. Dedup facts. Cite refs. Do not invent claims."
)


async def map_chunk(sc: SubcallPort, text: str, ref: ChunkRef) -> Note:
    """Map one chunk to a Note with provenance. Injects ref into note.refs.

    Guarantees: returned Note always contains the source ChunkRef (sha-keyed dedup).
    model output may omit the ref; we merge it unconditionally (snippet c5s05/c5s12).
    """
    raw_str = await sc.llm_query(f"{MAP_PROMPT}\n{text}")
    raw = json.loads(raw_str)
    note = parse_contract(Note, raw)
    # Inject source ref even if model omitted it (provenance guarantee)
    refs_with_self = tuple({r.sha: r for r in (*note.refs, ref)}.values())
    return Note(facts=note.facts, refs=refs_with_self)


async def reduce_notes(sc: SubcallPort, notes: tuple[Note, ...]) -> Synthesis:
    """Reduce multiple Notes into a Synthesis. Validates non-empty refs (provenance gate)."""
    packed = json.dumps([pack_contract(n) for n in notes])
    raw_str = await sc.llm_query(f"{REDUCE_PROMPT}\n{packed}")
    raw = json.loads(raw_str)
    return parse_contract(Synthesis, raw)
