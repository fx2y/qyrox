"""ORM row models. Dumb data containers: no methods, 1:1 with DB tables."""

from sqlalchemy import Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class RunRow(Base):
    __tablename__ = "run"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    created_at: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    input_contract_id: Mapped[str] = mapped_column(String, nullable=False)
    input_v: Mapped[int] = mapped_column(Integer, nullable=False)
    input_json: Mapped[str] = mapped_column(Text, nullable=False)


class StepRow(Base):
    __tablename__ = "step"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    run_id: Mapped[str] = mapped_column(String, ForeignKey("run.id"), nullable=False)
    idx: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    started_at: Mapped[float | None] = mapped_column(Float, nullable=True)
    ended_at: Mapped[float | None] = mapped_column(Float, nullable=True)
    state_contract_id: Mapped[str] = mapped_column(String, nullable=False)
    state_v: Mapped[int] = mapped_column(Integer, nullable=False)
    state_json: Mapped[str] = mapped_column(Text, nullable=False)
    err_json: Mapped[str | None] = mapped_column(Text, nullable=True)


class ToolCallRow(Base):
    __tablename__ = "tool_call"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    run_id: Mapped[str] = mapped_column(String, ForeignKey("run.id"), nullable=False)
    step_id: Mapped[str] = mapped_column(String, ForeignKey("step.id"), nullable=False)
    tool_id: Mapped[str] = mapped_column(String, nullable=False)
    in_contract_id: Mapped[str] = mapped_column(String, nullable=False)
    in_v: Mapped[int] = mapped_column(Integer, nullable=False)
    in_json: Mapped[str] = mapped_column(Text, nullable=False)
    out_contract_id: Mapped[str | None] = mapped_column(String, nullable=True)
    out_v: Mapped[int | None] = mapped_column(Integer, nullable=True)
    out_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    err_json: Mapped[str | None] = mapped_column(Text, nullable=True)


class BlobRow(Base):
    __tablename__ = "blob"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    run_id: Mapped[str] = mapped_column(String, ForeignKey("run.id"), nullable=False)
    mime: Mapped[str] = mapped_column(String, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    data: Mapped[bytes] = mapped_column(nullable=False)
