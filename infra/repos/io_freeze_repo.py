"""IoFreezeRepo: read-through cache for deterministic I/O replay."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from contracts.base import StoredEnvelope
from contracts.codec import pack_contract, parse_contract
from contracts.errors import Blame, Err, Kind
from infra.db.models import IoFreezeRow


class IoFreezeRepo:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def get_freeze(
        self, run_id: str, step_idx: int, call_key: str
    ) -> StoredEnvelope | None | Err:
        """Return cached output envelope, or None if not frozen yet."""
        try:
            row = (
                await self._s.execute(
                    select(IoFreezeRow).where(
                        IoFreezeRow.run_id == run_id,
                        IoFreezeRow.step_idx == step_idx,
                        IoFreezeRow.call_key == call_key,
                    )
                )
            ).scalar_one_or_none()
            if row is None:
                return None
            return parse_contract(StoredEnvelope, row.output)
        except Exception as exc:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg=str(exc))

    async def put_freeze(
        self, run_id: str, step_idx: int, call_key: str, output: StoredEnvelope
    ) -> None | Err:
        """Persist a frozen output; idempotent (unique PK guards double-write)."""
        try:
            self._s.add(
                IoFreezeRow(
                    run_id=run_id,
                    step_idx=step_idx,
                    call_key=call_key,
                    output=pack_contract(output),
                )
            )
            await self._s.flush()
        except Exception as exc:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg=str(exc))
