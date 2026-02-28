"""StepRepo: append-only step operations. No update_step; monotonic idx enforced here."""

import json
import uuid
from time import time

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from contracts.api import StepView
from contracts.codec import pack_contract
from contracts.errors import Blame, Err, Kind
from contracts.step import StepState, StepStatus
from infra.db.models import StepRow


def _step_times(status: StepStatus) -> tuple[float, float | None]:
    now = time()
    if status in {StepStatus.DONE, StepStatus.ERR}:
        return now, now
    return now, None


class StepRepo:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def append_step(
        self,
        run_id: str,
        idx: int,
        name: str,
        state: StepState,
        status: StepStatus,
    ) -> str | Err:
        try:
            step_id = str(uuid.uuid4())
            started_at, ended_at = _step_times(status)
            self._s.add(
                StepRow(
                    id=step_id,
                    run_id=run_id,
                    idx=idx,
                    name=name,
                    status=status,
                    started_at=started_at,
                    ended_at=ended_at,
                    state_contract_id=state.meta.id,
                    state_v=state.meta.v,
                    state_json=json.dumps(state.data),
                    err_json=json.dumps(pack_contract(state.err)) if state.err else None,
                )
            )
            await self._s.flush()
            return step_id
        except Exception as exc:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg=str(exc))

    async def next_idx(self, run_id: str) -> int | Err:
        """Return the next monotonic idx for run_id (max+1, or 0 if first)."""
        try:
            result = await self._s.execute(
                select(func.max(StepRow.idx)).where(StepRow.run_id == run_id)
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
                        select(StepRow).where(StepRow.run_id == run_id).order_by(StepRow.idx)
                    )
                )
                .scalars()
                .all()
            )
            return [
                StepView(
                    id=r.id,
                    run_id=r.run_id,
                    idx=r.idx,
                    name=r.name,
                    status=StepStatus(r.status),
                )
                for r in rows
            ]
        except Exception as exc:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg=str(exc))
