"""FakeModelGateway: deterministic test double for ModelGateway protocol.

Usage:
    gw = FakeModelGateway([RunOutput(...), Err(...)])
    result = await gw.run(inp)  # pops from queue in order; repeats last on exhaustion
"""

from __future__ import annotations

from contracts.agent import RunInput, RunOutput
from contracts.errors import Err
from runtime.ports.model import RunResult, ToolCallInfo


class FakeModelGateway:
    """Deterministic ModelGateway that replays preset outputs in order."""

    def __init__(
        self,
        outputs: list[RunOutput | Err],
        tool_calls: list[list[ToolCallInfo]] | None = None,
        *,
        raw_json: list[str | None] | None = None,
        model_id: str = "fake-model",
    ) -> None:
        if not outputs:
            raise ValueError("FakeModelGateway requires at least one preset output")
        self._outputs = list(outputs)
        # Per-call tool call fixtures; empty list if not provided or exhausted
        self._tool_calls: list[list[ToolCallInfo]] = tool_calls or []
        self._raw_json: list[str | None] = raw_json or []
        self._model_id = model_id
        self._idx = 0
        self.calls: list[RunInput] = []  # inspection

    async def run(self, inp: RunInput) -> RunOutput | Err:
        self.calls.append(inp)
        result = self._outputs[self._idx]
        self._idx = min(self._idx + 1, len(self._outputs) - 1)
        return result

    async def run_tracked(self, inp: RunInput) -> RunResult:
        """run + return captured tool calls for this call index (empty if none set)."""
        idx = self._idx  # capture before run() advances it
        output = await self.run(inp)
        tc = self._tool_calls[idx] if idx < len(self._tool_calls) else []
        raw_json = self._raw_json[idx] if idx < len(self._raw_json) else None
        return RunResult(
            output=output,
            model_id=self._model_id,
            raw_json=raw_json,
            tool_calls=tuple(tc),
        )
