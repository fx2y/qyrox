"""EventRepo: project events from step/run rows. Implements EventStore protocol."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from contracts.errors import Blame, Err, Kind
from contracts.events import EventEnvelope
from infra.db.models import RunRow, StepRow
from runtime.events.projector import project_run_events


class EventRepo:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def fetch_events_after(self, run_id: str, after_seq: int) -> list[EventEnvelope] | Err:
        """Project all run+step rows into typed EventEnvelopes; return those with seq > after_seq."""
        try:
            run_row = (
                await self._s.execute(select(RunRow).where(RunRow.id == run_id))
            ).scalar_one_or_none()
            if run_row is None:
                return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg="run not found")

            step_rows = (
                (
                    await self._s.execute(
                        select(StepRow).where(StepRow.run_id == run_id).order_by(StepRow.idx)
                    )
                )
                .scalars()
                .all()
            )

            all_events = project_run_events(run_row, list(step_rows))  # type: ignore[arg-type]
            return [e for e in all_events if e.seq > after_seq]
        except Exception as exc:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg=str(exc))
