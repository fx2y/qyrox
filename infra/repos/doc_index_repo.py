"""C5B DocIndexRepo: chunk summary index with deterministic tsvector-ranked retrieval.

Table: chunk_index (doc_id PK + chunk_sha PK, chunk_ref JSONB, summary, summary_tsv).
summary_tsv: PostgreSQL tsvector, GIN-indexed. Updated on upsert via to_tsvector().
search_refs: deterministic order — rank DESC, chunk_ref ASC (stable tie-break).
get_or_make_summary: cache-first; zero new rows on same (doc_id, chunk_sha) input.
Counters: cache_hits/cache_misses tracked per DocIndexRepo instance (C5B.4).
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from contracts.chunk import ChunkRef
from contracts.codec import pack_contract, parse_contract
from contracts.errors import Blame, Err, Kind
from infra.db.models import ChunkIndexRow


class DocIndexRepo:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session
        self.cache_hits: int = 0
        self.cache_misses: int = 0

    async def upsert_summary(
        self,
        doc_id: str,
        ref: ChunkRef,
        summary: str,
    ) -> None | Err:
        """Upsert chunk summary. Idempotent: same doc_id+chunk_sha → no new row.

        summary_tsv computed via to_tsvector('english', summary) on upsert.
        """
        try:
            stmt = (
                pg_insert(ChunkIndexRow)
                .values(
                    doc_id=doc_id,
                    chunk_sha=ref.sha,
                    chunk_ref=pack_contract(ref),
                    summary=summary,
                    summary_tsv=func.to_tsvector("english", summary),
                )
                .on_conflict_do_update(
                    index_elements=["doc_id", "chunk_sha"],
                    set_={
                        "summary": summary,
                        "summary_tsv": func.to_tsvector("english", summary),
                        "chunk_ref": pack_contract(ref),
                    },
                )
            )
            await self._s.execute(stmt)
            await self._s.flush()
            return None
        except Exception as exc:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg=str(exc))

    async def get_summary(self, doc_id: str, chunk_sha: str) -> str | None | Err:
        """Return cached summary for (doc_id, chunk_sha), or None on miss."""
        try:
            row = (
                await self._s.execute(
                    select(ChunkIndexRow).where(
                        ChunkIndexRow.doc_id == doc_id,
                        ChunkIndexRow.chunk_sha == chunk_sha,
                    )
                )
            ).scalar_one_or_none()
            return row.summary if row else None
        except Exception as exc:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg=str(exc))

    async def search_refs(
        self,
        doc_id: str,
        query: str,
        k: int = 10,
    ) -> list[ChunkRef] | Err:
        """Return top-k ChunkRefs for doc_id matching query.

        Ranking: tsvector rank DESC, chunk_ref ASC for deterministic tie-break.
        Same query+corpus → identical ordered list (stable policy).
        Uses snippet c5s08 pattern.
        """
        try:
            tsq = func.plainto_tsquery("english", query)
            rank_col = func.ts_rank(ChunkIndexRow.summary_tsv, tsq)
            rows = (
                await self._s.execute(
                    select(ChunkIndexRow.chunk_ref, rank_col.label("rank"))
                    .where(
                        ChunkIndexRow.doc_id == doc_id,
                        ChunkIndexRow.summary_tsv.op("@@")(tsq),
                    )
                    .order_by(rank_col.desc(), ChunkIndexRow.chunk_sha.asc())
                    .limit(k)
                )
            ).all()
            return [parse_contract(ChunkRef, row.chunk_ref) for row in rows]
        except Exception as exc:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg=str(exc))

    async def get_or_make_summary(
        self,
        doc_id: str,
        ref: ChunkRef,
        make: object,  # async () -> str
    ) -> str | Err:
        """Cache-first summary fetch. Zero new rows on same (doc_id, chunk_sha) input.

        Tracks cache_hits/cache_misses per instance for instrumentation (C5B.4).
        Implements snippet c5s09 pattern.
        """
        hit = await self.get_summary(doc_id, ref.sha)
        if isinstance(hit, Err):
            return hit
        if hit is not None:
            self.cache_hits += 1
            return hit
        self.cache_misses += 1
        summary = await make()  # type: ignore[operator]
        err = await self.upsert_summary(doc_id, ref, summary)
        if isinstance(err, Err):
            return err
        return summary
