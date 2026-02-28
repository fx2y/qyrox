"""Model gateway port: runtime-facing protocol for typed model calls.

Runtime usecases depend on ModelGateway; infra adapters implement it.
Unit tests use FakeModelGateway; production uses PydanticAIModelGateway.
"""

from typing import Protocol

from contracts.agent import RunInput, RunOutput
from contracts.errors import Err


class ModelGateway(Protocol):
    """Typed model call: input → output or durable error. No exceptions cross the seam."""

    async def run(self, inp: RunInput) -> RunOutput | Err: ...
