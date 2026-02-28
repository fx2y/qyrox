"""c2_reset: drop C1 tables, create exact C2 canonical ledger.

C2 schema: run / step / io_freeze / event / artifact.
- run.status is the only mutable field.
- event is append-only (no update/delete).
- step PK is (run_id, step_idx) — no surrogate UUID.
- io_freeze PK is (run_id, step_idx, call_key).

Revision ID: c2_reset
Revises: 54e88fc212c0
Create Date: 2026-02-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "c2_reset"
down_revision: str | Sequence[str] | None = "54e88fc212c0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # --- drop C1 tables (order respects FKs) ---
    op.drop_table("tool_call")
    op.drop_table("blob")
    op.drop_table("step")
    op.drop_table("run")

    # --- create C2 tables ---

    # run: run_id is caller-supplied (idempotency key from C2C+)
    op.create_table(
        "run",
        sa.Column("run_id", sa.Text(), primary_key=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("input", postgresql.JSONB(), nullable=False),  # StoredEnvelope
    )
    op.create_index("ix_run_created_at", "run", ["created_at"])

    # step: composite PK; no surrogate UUID; status removed (derived from output)
    op.create_table(
        "step",
        sa.Column("run_id", sa.Text(), sa.ForeignKey("run.run_id"), nullable=False),
        sa.Column("step_idx", sa.Integer(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("input", postgresql.JSONB(), nullable=False),  # StoredEnvelope
        sa.Column(
            "output", postgresql.JSONB(), nullable=True
        ),  # StoredEnvelope | null if in-flight
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("run_id", "step_idx"),
    )
    op.create_index("ix_step_run_idx", "step", ["run_id", "step_idx"])

    # io_freeze: deterministic read-through cache keyed by call_key
    op.create_table(
        "io_freeze",
        sa.Column("run_id", sa.Text(), sa.ForeignKey("run.run_id"), nullable=False),
        sa.Column("step_idx", sa.Integer(), nullable=False),
        sa.Column("call_key", sa.Text(), nullable=False),
        sa.Column("output", postgresql.JSONB(), nullable=False),  # StoredEnvelope
        sa.PrimaryKeyConstraint("run_id", "step_idx", "call_key"),
    )

    # event: append-only; seq is bigserial monotonic per-run
    op.create_table(
        "event",
        sa.Column("run_id", sa.Text(), sa.ForeignKey("run.run_id"), nullable=False),
        sa.Column("seq", sa.BigInteger(), nullable=False),
        sa.Column("ev", postgresql.JSONB(), nullable=False),  # EventEnvelope body
        sa.PrimaryKeyConstraint("run_id", "seq"),
    )
    op.create_index("ix_event_run_seq", "event", ["run_id", "seq"])

    # artifact: heavy audit data (model calls, tool dumps)
    op.create_table(
        "artifact",
        sa.Column("artifact_id", sa.Text(), primary_key=True),
        sa.Column("run_id", sa.Text(), sa.ForeignKey("run.run_id"), nullable=False),
        sa.Column("blob_uri", sa.Text(), nullable=False),
        sa.Column(
            "meta", postgresql.JSONB(), nullable=False
        ),  # StoredEnvelope describing what's stored
    )
    op.create_index("ix_artifact_run", "artifact", ["run_id"])


def downgrade() -> None:
    op.drop_index("ix_artifact_run", "artifact")
    op.drop_table("artifact")
    op.drop_index("ix_event_run_seq", "event")
    op.drop_table("event")
    op.drop_table("io_freeze")
    op.drop_index("ix_step_run_idx", "step")
    op.drop_table("step")
    op.drop_index("ix_run_created_at", "run")
    op.drop_table("run")

    # Restore C1 tables
    op.create_table(
        "run",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("created_at", sa.Float(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("input_contract_id", sa.String(), nullable=False),
        sa.Column("input_v", sa.Integer(), nullable=False),
        sa.Column("input_json", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_run_created_at", "run", ["created_at"])
    op.create_table(
        "blob",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("run_id", sa.String(), nullable=False),
        sa.Column("mime", sa.String(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("data", sa.LargeBinary(), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["run.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "step",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("run_id", sa.String(), nullable=False),
        sa.Column("idx", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("started_at", sa.Float(), nullable=True),
        sa.Column("ended_at", sa.Float(), nullable=True),
        sa.Column("state_contract_id", sa.String(), nullable=False),
        sa.Column("state_v", sa.Integer(), nullable=False),
        sa.Column("state_json", sa.Text(), nullable=False),
        sa.Column("err_json", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["run_id"], ["run.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_step_run_idx", "step", ["run_id", "idx"])
    op.create_index("ix_step_started_at", "step", ["run_id", "started_at"])
    op.create_table(
        "tool_call",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("run_id", sa.String(), nullable=False),
        sa.Column("step_id", sa.String(), nullable=False),
        sa.Column("tool_id", sa.String(), nullable=False),
        sa.Column("in_contract_id", sa.String(), nullable=False),
        sa.Column("in_v", sa.Integer(), nullable=False),
        sa.Column("in_json", sa.Text(), nullable=False),
        sa.Column("out_contract_id", sa.String(), nullable=True),
        sa.Column("out_v", sa.Integer(), nullable=True),
        sa.Column("out_json", sa.Text(), nullable=True),
        sa.Column("err_json", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["run_id"], ["run.id"]),
        sa.ForeignKeyConstraint(["step_id"], ["step.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_tool_call_step", "tool_call", ["step_id"])
