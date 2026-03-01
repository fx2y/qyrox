"""C5 chunk contracts: typed offsets for artifact-backed chunk storage.

ChunkRef is the only cross-layer handle for chunk content. Raw bytes never leave infra.
sha: blake2b-16 hex of raw chunk bytes (stable dedup key).
"""

from contracts.base import ContractModel

CHUNK_REF_ID = "chunk.ref"
CHUNK_REF_V = 1

CHUNK_ID = "chunk"
CHUNK_V = 1


class ChunkRef(ContractModel):
    """Immutable reference to a persisted chunk slice within a blob artifact."""

    blob_id: str  # ArtifactRow.artifact_id
    off: int  # byte offset within blob
    len: int  # byte length of chunk
    sha: str  # blake2b-16 hex of raw bytes (dedup/cache key)


class Chunk(ContractModel):
    """Full chunk with its reference. Used internally; never injected into prompts."""

    ref: ChunkRef
    text: str  # decoded chunk body; bounded by chunker size cap
