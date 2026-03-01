"""RunRepo: create/get/set_status/list_runs for C2 run rows. Returns contracts, never ORM."""

import base64
from datetime import UTC, datetime

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from contracts.api import RunListItem, RunListQuery, RunListView
from contracts.codec import pack_contract, pack_stored
from contracts.errors import Blame, Err, Kind
from contracts.run import RUN_SPEC_ID, RUN_SPEC_V, RunSpec, RunStatus, RunView
from contracts.step import StepKind
from infra.db.models import RunRow, StepRow

_CURSOR_SEP = "|"


class RunRepo:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def create_run(self, run_id: str, spec: RunSpec) -> None | Err:
        """Insert a new run row. Duplicate run_id is idempotent (no-op)."""
        try:
            envelope = pack_contract(pack_stored(RUN_SPEC_ID, RUN_SPEC_V, spec))
            stmt = (
                pg_insert(RunRow)
                .values(
                    run_id=run_id,
                    status=RunStatus.PENDING,
                    created_at=datetime.now(UTC),
                    input=envelope,
                )
                .on_conflict_do_nothing(index_elements=[RunRow.run_id])
            )
            await self._s.execute(stmt)
        except Exception as exc:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg=str(exc))

    async def set_run_status(self, run_id: str, status: RunStatus) -> None | Err:
        try:
            result = await self._s.execute(
                update(RunRow).where(RunRow.run_id == run_id).values(status=status)
            )
            rowcount = getattr(result, "rowcount", None)
            if rowcount != 1:
                return Err(
                    kind=Kind.DB,
                    retryable=False,
                    blame=Blame.SYS,
                    msg=f"run not found: {run_id}",
                )
            await self._s.flush()
        except Exception as exc:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg=str(exc))

    async def get_run(self, run_id: str) -> RunView | None | Err:
        try:
            row = (
                await self._s.execute(select(RunRow).where(RunRow.run_id == run_id))
            ).scalar_one_or_none()
            if row is None:
                return None
            return RunView(run_id=row.run_id, status=RunStatus(row.status))
        except Exception as exc:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg=str(exc))

    async def list_runs(self, query: RunListQuery) -> RunListView | Err:
        """Cursor-paginated run list with last-step summary via single outerjoin query."""
        try:
            limit = max(1, min(query.limit, 200))

            # Correlated subquery: max step_idx per run
            last_step_subq = (
                select(func.max(StepRow.step_idx))
                .where(StepRow.run_id == RunRow.run_id)
                .correlate(RunRow)
                .scalar_subquery()
            )

            stmt = (
                select(RunRow, StepRow)
                .outerjoin(
                    StepRow,
                    and_(
                        StepRow.run_id == RunRow.run_id,
                        StepRow.step_idx == last_step_subq,
                    ),
                )
                .order_by(RunRow.created_at.desc(), RunRow.run_id.desc())
            )

            if query.status:
                stmt = stmt.where(RunRow.status.in_(list(query.status)))
            if query.q:
                stmt = stmt.where(RunRow.run_id.ilike(f"%{query.q}%"))
            if query.cursor:
                ts, rid = _decode_cursor(query.cursor)
                if ts is not None:
                    stmt = stmt.where(
                        or_(
                            RunRow.created_at < ts,
                            and_(RunRow.created_at == ts, RunRow.run_id < rid),
                        )
                    )

            stmt = stmt.limit(limit + 1)
            rows = (await self._s.execute(stmt)).all()

            next_cursor: str | None = None
            if len(rows) > limit:
                rows = rows[:limit]
                last_run = rows[-1][0]
                next_cursor = _encode_cursor(last_run.created_at, last_run.run_id)

            items = [_make_run_list_item(run_row, step_row) for run_row, step_row in rows]
            return RunListView(items=tuple(items), next_cursor=next_cursor)
        except Exception as exc:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg=str(exc))


def _make_run_stored(spec: RunSpec) -> dict:
    """Build a StoredEnvelope dict for run.input column."""
    return pack_contract(pack_stored(RUN_SPEC_ID, RUN_SPEC_V, spec))


def _encode_cursor(created_at: datetime, run_id: str) -> str:
    raw = f"{created_at.isoformat()}{_CURSOR_SEP}{run_id}"
    return base64.b64encode(raw.encode()).decode()


def _decode_cursor(cursor: str) -> tuple[datetime | None, str]:
    try:
        raw = base64.b64decode(cursor.encode()).decode()
        ts_str, rid = raw.rsplit(_CURSOR_SEP, 1)
        return datetime.fromisoformat(ts_str), rid
    except Exception:
        return None, ""


def _make_run_list_item(run_row: RunRow, step_row: StepRow | None) -> RunListItem:
    duration_ms: int | None = None
    last_step_kind: StepKind | None = None
    last_step_idx: int | None = None
    if step_row is not None:
        last_step_kind = StepKind(step_row.kind)
        last_step_idx = step_row.step_idx
        if step_row.started_at and step_row.ended_at:
            duration_ms = int((step_row.ended_at - step_row.started_at).total_seconds() * 1000)
    return RunListItem(
        run_id=run_row.run_id,
        status=RunStatus(run_row.status),
        created_at=run_row.created_at,
        duration_ms=duration_ms,
        last_step_kind=last_step_kind,
        last_step_idx=last_step_idx,
    )
