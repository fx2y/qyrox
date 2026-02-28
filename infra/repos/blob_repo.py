"""BlobRepo: append-only blob rows. Computes sha256 + size from raw bytes."""

import hashlib
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from contracts.errors import Blame, Err, Kind
from contracts.step import BlobMeta
from infra.db.models import BlobRow


class BlobRepo:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def append_blob(self, run_id: str, mime: str, data: bytes) -> BlobMeta | Err:
        try:
            blob_id = str(uuid.uuid4())
            sha = hashlib.sha256(data).hexdigest()
            self._s.add(
                BlobRow(
                    id=blob_id,
                    run_id=run_id,
                    mime=mime,
                    size_bytes=len(data),
                    sha256=sha,
                    data=data,
                )
            )
            await self._s.flush()
            return BlobMeta(
                id=blob_id,
                run_id=run_id,
                mime=mime,
                sha256=sha,
                size_bytes=len(data),
            )
        except Exception as exc:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg=str(exc))
