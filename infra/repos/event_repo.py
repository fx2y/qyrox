"""EventRepo: project events from step/run rows. Full projection implemented in C0E."""

from sqlalchemy.ext.asyncio import AsyncSession

from contracts.errors import Err
from contracts.events import EventEnvelope


class EventRepo:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def fetch_events_after(self, run_id: str, after_ts: float) -> list[EventEnvelope] | Err:
        # C0E will project from step rows; stub returns empty for now
        return []
