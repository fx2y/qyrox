"""Artifact contracts: references to heavy audit data stored outside step rows."""

from contracts.base import ContractModel

ARTIFACT_REF_ID = "artifact.ref"
ARTIFACT_REF_V = 1


class ArtifactRef(ContractModel):
    """Reference to a stored artifact (model audit trace, tool call dump, etc.).

    blob_uri is an opaque identifier (e.g. 's3://bucket/key' or 'local://sha256').
    meta carries schema_id/schema_v/body describing what's stored.
    """

    artifact_id: str
    run_id: str
    blob_uri: str
    meta: dict[str, object]
