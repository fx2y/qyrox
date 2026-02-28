"""Agent I/O contracts: minimal typed input/output for model gateway calls."""

from contracts.base import ContractMeta, ContractModel

AGENT_CONTRACT_ID = "agent"
RUN_INPUT_V = 1
RUN_OUTPUT_V = 1


class RunInput(ContractModel):
    """Normalized input handed to the model gateway. Semantic fields only."""

    meta: ContractMeta
    run_id: str
    user_text: str


class RunOutput(ContractModel):
    """Typed model output. Must be non-empty; semantic validator enforces this."""

    meta: ContractMeta
    answer: str
