"""Model gateway port: runtime-facing protocol for typed model calls.

Runtime usecases depend on ModelGateway; infra adapters implement it.
Unit tests use FakeModelGateway; production uses PydanticAIModelGateway.
"""

from dataclasses import dataclass, field
from typing import Protocol

from contracts.agent import RunInput, RunOutput
from contracts.errors import Err


@dataclass
class ToolCallInfo:
    """Captured tool invocation extracted from agent run messages."""

    tool_name: str
    in_payload: dict[str, object]
    out_payload: dict[str, object] | None = None
    err_msg: str | None = None


@dataclass
class RunResult:
    """Full result of a tracked model run: output + captured tool calls."""

    output: RunOutput | Err
    tool_calls: list[ToolCallInfo] = field(default_factory=list)


class ModelGateway(Protocol):
    """Typed model call: input → output or durable error. No exceptions cross the seam."""

    async def run(self, inp: RunInput) -> RunOutput | Err: ...

    async def run_tracked(self, inp: RunInput) -> RunResult:
        """Run and capture tool call info for persistence. Default: no tool calls."""
        return RunResult(output=await self.run(inp))
