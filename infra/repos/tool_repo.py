"""ToolCallRepo: append-only tool_call rows. Returns row id or Err."""

import json

from sqlalchemy.ext.asyncio import AsyncSession

from contracts.codec import pack_contract
from contracts.errors import Blame, Err, Kind
from contracts.tool_call import ToolCallRecord
from infra.db.models import ToolCallRow


class ToolCallRepo:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def append_tool_call(self, record: ToolCallRecord) -> str | Err:
        try:
            self._s.add(
                ToolCallRow(
                    id=record.id,
                    run_id=record.run_id,
                    step_id=record.step_id,
                    tool_id=record.tool_id,
                    in_contract_id=record.in_meta.id,
                    in_v=record.in_meta.v,
                    in_json=json.dumps(record.in_payload),
                    out_contract_id=record.out_meta.id if record.out_meta else None,
                    out_v=record.out_meta.v if record.out_meta else None,
                    out_json=json.dumps(record.out_payload) if record.out_payload else None,
                    err_json=json.dumps(pack_contract(record.err)) if record.err else None,
                )
            )
            await self._s.flush()
            return record.id
        except Exception as exc:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg=str(exc))
