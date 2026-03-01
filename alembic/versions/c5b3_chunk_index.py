"""C5B.3: chunk_index table for deterministic tsvector-ranked chunk retrieval.

Enables DocIndexRepo.search_refs to use plainto_tsquery @@ summary_tsv with
ts_rank ordering. GIN index on summary_tsv for O(log n) FTS queries.
Primary key: (doc_id, chunk_sha) — idempotent upsert on same chunk.

Revision ID: c5b3_chunk_index
Revises: c4d5_event_gin_idx
Create Date: 2026-03-01
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "c5b3_chunk_index"
down_revision: str = "c4d5_event_gin_idx"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chunk_index",
        sa.Column("doc_id", sa.Text, primary_key=True, nullable=False),
        sa.Column("chunk_sha", sa.Text, primary_key=True, nullable=False),
        sa.Column("chunk_ref", postgresql.JSONB, nullable=False),
        sa.Column("summary", sa.Text, nullable=False),
        sa.Column("summary_tsv", postgresql.TSVECTOR, nullable=False),
    )
    op.create_index(
        "chunk_index_tsv_idx",
        "chunk_index",
        ["summary_tsv"],
        postgresql_using="gin",
    )


def downgrade() -> None:
    op.drop_index("chunk_index_tsv_idx", "chunk_index")
    op.drop_table("chunk_index")
