"""Model-call audit contracts: immutable artifact record for every model invocation."""

from contracts.base import ContractModel
from contracts.errors import Err

MODEL_CALL_ID = "model_call"
MODEL_CALL_V = 2


class ModelCallRecord(ContractModel):
    """Immutable audit record for one model call. Stored as artifact (JSON blob).

    step_idx: execution step index (replaces C1's opaque step_id UUID).
    raw_json: pydantic-ai all_messages_json() bytes decoded to str (None on err).
    parsed: RunOutput body dict (None on parse failure or err).
    """

    run_id: str
    step_idx: int
    model_id: str
    prompt: str
    raw_json: str | None = None
    parsed: dict[str, object] | None = None
    err: Err | None = None
