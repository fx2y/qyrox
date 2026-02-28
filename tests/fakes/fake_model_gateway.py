"""FakeModelGateway: deterministic test double for ModelGateway protocol.

Usage:
    gw = FakeModelGateway([RunOutput(...), Err(...)])
    result = await gw.run(inp)  # pops from queue in order; repeats last on exhaustion
"""

from __future__ import annotations

from contracts.agent import RunInput, RunOutput
from contracts.errors import Err


class FakeModelGateway:
    """Deterministic ModelGateway that replays preset outputs in order."""

    def __init__(self, outputs: list[RunOutput | Err]) -> None:
        if not outputs:
            raise ValueError("FakeModelGateway requires at least one preset output")
        self._outputs = list(outputs)
        self._idx = 0
        self.calls: list[RunInput] = []  # inspection

    async def run(self, inp: RunInput) -> RunOutput | Err:
        self.calls.append(inp)
        result = self._outputs[self._idx]
        # Advance index, clamp at last element (repeat last on exhaustion)
        self._idx = min(self._idx + 1, len(self._outputs) - 1)
        return result
