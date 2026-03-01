"""C4D.5: GIN index on event(ev) for fast JSONB containment queries.

Enables _find_existing_event_seq to use @> (JSONB containment) in O(1)
instead of fetching all events and scanning in Python.

Revision ID: c4d5_event_gin_idx
Revises: c2_reset
Create Date: 2026-03-01
"""

from __future__ import annotations

from alembic import op

revision: str = "c4d5_event_gin_idx"
down_revision: str = "c2_reset"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_event_ev_gin",
        "event",
        ["ev"],
        postgresql_using="gin",
    )


def downgrade() -> None:
    op.drop_index("ix_event_ev_gin", "event")
