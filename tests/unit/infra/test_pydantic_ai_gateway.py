"""Unit tests for infra.model.pydantic_ai_gateway loop-guard behavior."""

from __future__ import annotations

from pydantic_ai.exceptions import UsageLimitExceeded

from contracts.agent import RunInput, RunOutput
from contracts.base import ContractMeta
from contracts.errors import Blame, Err, Kind
from infra.model import pydantic_ai_gateway as gateway_mod

_META = ContractMeta(id="agent", v=1)


def _inp(text: str = "hello") -> RunInput:
    return RunInput(meta=_META, run_id="run-1", user_text=text)


async def test_run_agent_enforces_usage_limits() -> None:
    class _RunResult:
        def __init__(self) -> None:
            self.output = gateway_mod._AgentOutput(answer="bounded answer")

        def all_messages_json(self) -> bytes:
            return b"[]"

    class _FakeAgent:
        def __init__(self) -> None:
            self.seen_limits = None

        async def run(self, user_text: str, **kwargs):
            self.seen_limits = kwargs.get("usage_limits")
            return _RunResult()

    fake = _FakeAgent()
    tracked = await gateway_mod._run_agent(fake, _inp("explain replay safety"))
    assert isinstance(tracked.result, RunOutput)
    assert tracked.result.answer == "bounded answer"
    assert fake.seen_limits is not None
    assert fake.seen_limits.request_limit == gateway_mod._MAX_MODEL_REQUESTS
    assert fake.seen_limits.tool_calls_limit == gateway_mod._MAX_TOOL_CALLS


async def test_run_agent_maps_usage_limit_exceeded_to_model_err() -> None:
    class _FakeAgent:
        async def run(self, user_text: str, **kwargs):
            raise UsageLimitExceeded("tool calls exceeded")

    tracked = await gateway_mod._run_agent(_FakeAgent(), _inp("replay safety"))
    assert isinstance(tracked.result, Err)
    assert tracked.result.kind == Kind.MODEL
    assert tracked.result.retryable is False
    assert tracked.result.blame == Blame.MODEL
    assert "usage limits exceeded" in tracked.result.msg.lower()
    assert tracked.result.data == {
        "request_limit": gateway_mod._MAX_MODEL_REQUESTS,
        "tool_calls_limit": gateway_mod._MAX_TOOL_CALLS,
    }
