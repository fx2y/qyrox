"""Model gateway port: runtime-facing protocol for typed model calls.

Runtime usecases depend on ModelGateway; infra adapters implement it.
Unit tests use FakeModelGateway; production uses PydanticAIModelGateway.
"""

from dataclasses import dataclass
from typing import Protocol

from contracts.agent import RunInput, RunOutput
from contracts.base import ContractMeta
from contracts.errors import Err


@dataclass(frozen=True)
class ToolCallInfo:
    """Captured tool invocation extracted from agent run messages."""

    tool_id: str
    in_meta: ContractMeta
    in_payload: dict[str, object]
    out_meta: ContractMeta | None = None
    out_payload: dict[str, object] | None = None
    err: Err | None = None


@dataclass(frozen=True)
class RunResult:
    """Full result of a tracked model run: output + captured tool calls."""

    output: RunOutput | Err
    model_id: str
    raw_json: str | None = None
    tool_calls: tuple[ToolCallInfo, ...] = ()


class ModelGateway(Protocol):
    """Typed model call: input → output or durable error. No exceptions cross the seam."""

    async def run(self, inp: RunInput) -> RunOutput | Err: ...

    async def run_tracked(self, inp: RunInput) -> RunResult:
        """Run and capture tool call info for persistence. Default: no tool calls."""
        return RunResult(output=await self.run(inp), model_id="unknown")
