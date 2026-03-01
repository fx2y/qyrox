"""ORM row models for C2 canonical schema. Dumb data containers: no methods."""

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, Integer, Text
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class RunRow(Base):
    __tablename__ = "run"

    run_id: Mapped[str] = mapped_column(Text, primary_key=True)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    input: Mapped[dict] = mapped_column(JSONB, nullable=False)  # StoredEnvelope


class StepRow(Base):
    __tablename__ = "step"

    run_id: Mapped[str] = mapped_column(Text, ForeignKey("run.run_id"), primary_key=True)
    step_idx: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    input: Mapped[dict] = mapped_column(JSONB, nullable=False)  # StoredEnvelope
    output: Mapped[dict | None] = mapped_column(JSONB, nullable=True)  # StoredEnvelope | None
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class IoFreezeRow(Base):
    __tablename__ = "io_freeze"

    run_id: Mapped[str] = mapped_column(Text, ForeignKey("run.run_id"), primary_key=True)
    step_idx: Mapped[int] = mapped_column(Integer, primary_key=True)
    call_key: Mapped[str] = mapped_column(Text, primary_key=True)
    output: Mapped[dict] = mapped_column(JSONB, nullable=False)  # StoredEnvelope


class EventRow(Base):
    __tablename__ = "event"

    run_id: Mapped[str] = mapped_column(Text, ForeignKey("run.run_id"), primary_key=True)
    seq: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    ev: Mapped[dict] = mapped_column(JSONB, nullable=False)  # EventEnvelope body


class ArtifactRow(Base):
    __tablename__ = "artifact"

    artifact_id: Mapped[str] = mapped_column(Text, primary_key=True)
    run_id: Mapped[str] = mapped_column(Text, ForeignKey("run.run_id"), nullable=False)
    blob_uri: Mapped[str] = mapped_column(Text, nullable=False)
    meta: Mapped[dict] = mapped_column(JSONB, nullable=False)  # StoredEnvelope


class ChunkIndexRow(Base):
    """C5B: document chunk summary index for deterministic tsvector-ranked retrieval."""

    __tablename__ = "chunk_index"
    __table_args__ = (Index("chunk_index_tsv_idx", "summary_tsv", postgresql_using="gin"),)

    doc_id: Mapped[str] = mapped_column(Text, primary_key=True)
    chunk_sha: Mapped[str] = mapped_column(Text, primary_key=True)  # ChunkRef.sha (dedup key)
    chunk_ref: Mapped[dict] = mapped_column(JSONB, nullable=False)  # packed ChunkRef
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    summary_tsv: Mapped[object] = mapped_column(TSVECTOR, nullable=False)
