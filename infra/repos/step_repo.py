"""StepRepo: append-only step operations for C2 schema. No update_step."""

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from contracts.api import StepDetailView, StepView
from contracts.base import StoredEnvelope
from contracts.codec import pack_contract
from contracts.errors import Blame, Err, Kind
from contracts.step import StepKind
from infra.db.models import StepRow


class StepRepo:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def append_step(
        self,
        run_id: str,
        step_idx: int,
        kind: StepKind,
        input_env: StoredEnvelope,
        output_env: StoredEnvelope | None = None,
    ) -> None | Err:
        """Append a completed step row. step_idx must be pre-calculated via next_step_idx."""
        try:
            now = datetime.now(UTC)
            self._s.add(
                StepRow(
                    run_id=run_id,
                    step_idx=step_idx,
                    kind=kind,
                    input=pack_contract(input_env),
                    output=pack_contract(output_env) if output_env is not None else None,
                    started_at=now,
                    ended_at=now if output_env is not None else None,
                )
            )
            await self._s.flush()
        except Exception as exc:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg=str(exc))

    async def next_step_idx(self, run_id: str) -> int | Err:
        """Return next monotonic step_idx for run_id (max+1, or 0 if first)."""
        try:
            result = await self._s.execute(
                select(func.max(StepRow.step_idx)).where(StepRow.run_id == run_id)
            )
            max_idx = result.scalar_one_or_none()
            return 0 if max_idx is None else max_idx + 1
        except Exception as exc:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg=str(exc))

    async def list_steps(self, run_id: str) -> list[StepView] | Err:
        try:
            rows = (
                (
                    await self._s.execute(
                        select(StepRow).where(StepRow.run_id == run_id).order_by(StepRow.step_idx)
                    )
                )
                .scalars()
                .all()
            )
            return [
                StepView(run_id=r.run_id, step_idx=r.step_idx, kind=StepKind(r.kind)) for r in rows
            ]
        except Exception as exc:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg=str(exc))

    async def list_step_rows(self, run_id: str) -> list[dict[str, object]] | Err:
        """Return full step facts for trace export (timing + envelopes)."""
        try:
            rows = (
                (
                    await self._s.execute(
                        select(StepRow).where(StepRow.run_id == run_id).order_by(StepRow.step_idx)
                    )
                )
                .scalars()
                .all()
            )
            out: list[dict[str, object]] = []
            for row in rows:
                out.append(
                    {
                        "run_id": row.run_id,
                        "step_idx": row.step_idx,
                        "kind": str(row.kind),
                        "started_at": row.started_at.isoformat() if row.started_at else None,
                        "ended_at": row.ended_at.isoformat() if row.ended_at else None,
                        "input": row.input,
                        "output": row.output,
                    }
                )
            return out
        except Exception as exc:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg=str(exc))

    async def get_step_row(self, run_id: str, step_idx: int) -> StepDetailView | None | Err:
        """Return full step detail for a single (run_id, step_idx)."""
        try:
            row = (
                await self._s.execute(
                    select(StepRow).where(
                        StepRow.run_id == run_id, StepRow.step_idx == step_idx
                    )
                )
            ).scalar_one_or_none()
            if row is None:
                return None
            duration_ms: int | None = None
            if row.started_at and row.ended_at:
                duration_ms = int((row.ended_at - row.started_at).total_seconds() * 1000)
            return StepDetailView(
                run_id=row.run_id,
                step_idx=row.step_idx,
                kind=StepKind(row.kind),
                started_at=row.started_at,
                ended_at=row.ended_at,
                duration_ms=duration_ms,
                input=row.input,
                output=row.output,
            )
        except Exception as exc:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg=str(exc))
