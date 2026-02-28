"""RunRepo: create/get/set_status for run rows. Returns contracts, never ORM entities."""

import json
import uuid
from time import time

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from contracts.codec import pack_contract
from contracts.errors import Blame, Err, Kind
from contracts.run import RunInputEnvelope, RunStatus, RunView
from infra.db.models import RunRow


class RunRepo:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def create_run(self, envelope: RunInputEnvelope) -> str | Err:
        try:
            run_id = str(uuid.uuid4())
            self._s.add(
                RunRow(
                    id=run_id,
                    created_at=time(),
                    status=RunStatus.PENDING,
                    input_contract_id=envelope.meta.id,
                    input_v=envelope.meta.v,
                    input_json=json.dumps(
                        {"user_text": pack_contract(envelope)["user_text"]},
                    ),
                )
            )
            await self._s.flush()
            return run_id
        except Exception as exc:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg=str(exc))

    async def set_run_status(self, run_id: str, status: RunStatus) -> None | Err:
        try:
            result = await self._s.execute(
                update(RunRow).where(RunRow.id == run_id).values(status=status)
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
                await self._s.execute(select(RunRow).where(RunRow.id == run_id))
            ).scalar_one_or_none()
            if row is None:
                return None
            return RunView(
                id=row.id,
                status=RunStatus(row.status),
                input_contract_id=row.input_contract_id,
                input_v=row.input_v,
            )
        except Exception as exc:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg=str(exc))
