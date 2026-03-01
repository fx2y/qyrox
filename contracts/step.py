"""Step and freeze contracts: ledger row shapes for execution facts."""

from enum import StrEnum

from contracts.base import ContractModel
from contracts.errors import Err

STEP_SPEC_ID = "step.spec"
STEP_SPEC_V = 1
IO_FREEZE_ID = "io_freeze"
IO_FREEZE_V = 1


class StepKind(StrEnum):
    NORMALIZE = "normalize"
    MODEL_CALL = "model_call"
    CODE_EXEC = "code_exec"
    TOOL_CALL = "tool_call"
    MCP_CALL = "mcp_call"
    REDUCE = "reduce"
    ARTIFACT = "artifact"
    FINALIZE = "finalize"


class StepSpec(ContractModel):
    """Input stored in step.input jsonb: describes what this step does."""

    kind: StepKind
    data: dict[str, object]


class StepOutput(ContractModel):
    """Output stored in step.output jsonb: result of executing this step."""

    data: dict[str, object]
    err: Err | None = None


class IoFreezeRecord(ContractModel):
    """Read-through cache record stored in io_freeze table.

    call_key is a deterministic hash of (tool_name, args).
    output is the frozen tool result for replay fidelity.
    """

    call_key: str
    output: dict[str, object]
