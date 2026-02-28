"""normalize_input: pure step0 function. No I/O; no provider imports."""

from contracts.agent import AGENT_CONTRACT_ID, RUN_INPUT_V, RunInput
from contracts.base import ContractMeta
from contracts.step import StepState

_STATE_META = ContractMeta(id=AGENT_CONTRACT_ID, v=RUN_INPUT_V)


def normalize_input(inp: RunInput) -> tuple[RunInput, StepState]:
    """Return (unchanged RunInput, StepState) for step0. Deterministic, no side effects."""
    state = StepState(
        meta=_STATE_META,
        data={"run_id": inp.run_id, "user_text": inp.user_text},
    )
    return inp, state
