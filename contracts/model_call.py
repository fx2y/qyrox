"""Model-call audit contracts: immutable ledger record for every model invocation."""

from contracts.base import ContractMeta, ContractModel
from contracts.errors import Err

MODEL_CALL_CONTRACT_ID = "model_call"
MODEL_CALL_V = 1


class ModelCallRecord(ContractModel):
    """Immutable audit record for one model call. Stored as blob (JSON) per call.

    Fields are bounded: prompt truncated at caller side if needed.
    raw_json: pydantic-ai all_messages_json() bytes decoded to str (may be None on err).
    parsed: RunOutput.model_dump() (None on parse failure or err).
    """

    meta: ContractMeta
    id: str
    run_id: str
    step_id: str | None
    model_id: str
    prompt: str
    raw_json: str | None = None
    parsed: dict[str, object] | None = None
    err: Err | None = None
