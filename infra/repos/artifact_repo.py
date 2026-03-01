"""ArtifactRepo: append audit artifacts (model calls, tool dumps) to artifact table."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from contracts.base import StoredEnvelope
from contracts.codec import pack_contract
from contracts.errors import Blame, Err, Kind
from infra.db.models import ArtifactRow


class ArtifactRepo:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def append_artifact(
        self,
        run_id: str,
        blob_uri: str,
        meta: StoredEnvelope,
    ) -> str | Err:
        """Store an artifact reference. Returns artifact_id."""
        try:
            artifact_id = str(uuid.uuid4())
            self._s.add(
                ArtifactRow(
                    artifact_id=artifact_id,
                    run_id=run_id,
                    blob_uri=blob_uri,
                    meta=pack_contract(meta),
                )
            )
            await self._s.flush()
            return artifact_id
        except Exception as exc:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg=str(exc))

    async def list_artifacts(self, run_id: str) -> list[dict[str, object]] | Err:
        """List artifact references for trace export."""
        try:
            rows = (
                (
                    await self._s.execute(
                        select(ArtifactRow)
                        .where(ArtifactRow.run_id == run_id)
                        .order_by(ArtifactRow.artifact_id)
                    )
                )
                .scalars()
                .all()
            )
            return [
                {
                    "artifact_id": row.artifact_id,
                    "run_id": row.run_id,
                    "blob_uri": row.blob_uri,
                    "meta": row.meta,
                }
                for row in rows
            ]
        except Exception as exc:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg=str(exc))

    async def get_artifact(self, run_id: str, blob_uri: str) -> dict[str, object] | None | Err:
        """Fetch one artifact payload by (run_id, blob_uri)."""
        try:
            row = (
                await self._s.execute(
                    select(ArtifactRow).where(
                        ArtifactRow.run_id == run_id,
                        ArtifactRow.blob_uri == blob_uri,
                    )
                )
            ).scalar_one_or_none()
            if row is None:
                return None
            return {
                "artifact_id": row.artifact_id,
                "run_id": row.run_id,
                "blob_uri": row.blob_uri,
                "meta": row.meta,
            }
        except Exception as exc:
            return Err(kind=Kind.DB, retryable=False, blame=Blame.SYS, msg=str(exc))
