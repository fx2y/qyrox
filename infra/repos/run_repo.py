"""RunRepo: create/get/set_status for C2 run rows. Returns contracts, never ORM."""

from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from contracts.codec import pack_contract, pack_stored
from contracts.errors import Blame, Err, Kind
from contracts.run import RUN_SPEC_ID, RUN_SPEC_V, RunSpec, RunStatus, RunView
from infra.db.models import RunRow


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


def _make_run_stored(spec: RunSpec) -> dict:
    """Build a StoredEnvelope dict for run.input column."""
    return pack_contract(pack_stored(RUN_SPEC_ID, RUN_SPEC_V, spec))
