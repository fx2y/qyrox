"""EventRepo: append-only event table reads/writes. Source of truth, not projection."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from contracts.codec import pack_contract, parse_contract
from contracts.errors import Blame, Err, Kind
from contracts.events import EventEnvelope
from infra.db.models import EventRow


class EventRepo:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def append_event(self, run_id: str, event: EventEnvelope) -> None | Err:
        """Append one event to the event table. seq must be pre-assigned (monotonic)."""
        try:
            self._s.add(
                EventRow(
                    run_id=run_id,
                    seq=event.seq,
                    ev=pack_contract(event),
                )
            )
            await self._s.flush()
        except Exception as exc:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg=str(exc))

    async def fetch_events_after(self, run_id: str, after_seq: int) -> list[EventEnvelope] | Err:
        """Return events with seq > after_seq, ordered by seq."""
        try:
            rows = (
                (
                    await self._s.execute(
                        select(EventRow)
                        .where(EventRow.run_id == run_id, EventRow.seq > after_seq)
                        .order_by(EventRow.seq)
                    )
                )
                .scalars()
                .all()
            )
            return [parse_contract(EventEnvelope, r.ev) for r in rows]
        except Exception as exc:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg=str(exc))
