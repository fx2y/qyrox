"""finalize_output: pure step3 function. Maps RunOutput|Err to StepState."""

from contracts.agent import AGENT_CONTRACT_ID, RUN_OUTPUT_V, RunOutput
from contracts.base import ContractMeta
from contracts.errors import Err
from contracts.step import StepState

_STATE_META = ContractMeta(id=AGENT_CONTRACT_ID, v=RUN_OUTPUT_V)


def finalize_output(result: RunOutput | Err) -> StepState:
    """Map pipeline result to a final StepState. Pure; no side effects."""
    if isinstance(result, RunOutput):
        return StepState(meta=_STATE_META, data={"answer": result.answer})
    return StepState(meta=_STATE_META, data={}, err=result)
