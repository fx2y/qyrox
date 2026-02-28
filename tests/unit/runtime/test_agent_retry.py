"""Unit tests: PydanticAI adapter retry + semantic validator with FunctionModel."""

from __future__ import annotations

import json

from pydantic_ai.messages import ModelResponse, TextPart
from pydantic_ai.models.function import FunctionModel

from contracts.agent import RunInput, RunOutput
from contracts.base import ContractMeta
from contracts.errors import Err
from infra.model.pydantic_ai_gateway import PydanticAIModelGateway, build_agent

_META = ContractMeta(id="agent", v=1)


def _inp(text: str = "what is the answer?") -> RunInput:
    return RunInput(meta=_META, run_id="run-test", user_text=text)


def _make_fn_model(outputs: list[str]):
    """Return a FunctionModel that replays JSON strings in order."""
    call_count = [0]

    def fn(messages, info):
        idx = min(call_count[0], len(outputs) - 1)
        call_count[0] += 1
        return ModelResponse(parts=[TextPart(content=outputs[idx])])

    return FunctionModel(fn)


async def test_good_output_passes_validator():
    """Semantic validator passes a long enough answer."""
    agent = build_agent(model=_make_fn_model([json.dumps({"answer": "hello world"})]))

    # Use gateway with custom model
    gw = PydanticAIModelGateway.__new__(PydanticAIModelGateway)
    gw._model_id = "test"
    gw._agent = agent
    result = await gw.run(_inp())
    assert isinstance(result, RunOutput)
    assert result.answer == "hello world"


async def test_short_answer_triggers_retry():
    """Short answer triggers ModelRetry; after retries exhausted returns Err."""
    # Always returns short answer → retries exhaust → Err
    agent = build_agent(model=_make_fn_model([json.dumps({"answer": "hi"})] * 10), retries=2)
    gw = PydanticAIModelGateway.__new__(PydanticAIModelGateway)
    gw._model_id = "test"
    gw._agent = agent
    result = await gw.run(_inp())
    assert isinstance(result, Err)
    assert "retry budget exhausted" in result.msg


async def test_retry_succeeds_on_third_attempt():
    """Short answer on first 2 attempts, good on 3rd → RunOutput returned."""
    outputs = [
        json.dumps({"answer": "hi"}),  # retry 1
        json.dumps({"answer": "ok"}),  # retry 2
        json.dumps({"answer": "hello world"}),  # success
    ]
    agent = build_agent(model=_make_fn_model(outputs), retries=2)
    gw = PydanticAIModelGateway.__new__(PydanticAIModelGateway)
    gw._model_id = "test"
    gw._agent = agent
    result = await gw.run(_inp())
    assert isinstance(result, RunOutput)
    assert result.answer == "hello world"


async def test_gateway_run_err_on_exception():
    """Non-pydantic-ai exceptions are caught and returned as Err(retryable=True)."""

    def bad_fn(messages, info):
        raise RuntimeError("network down")

    agent = build_agent(model=FunctionModel(bad_fn))
    gw = PydanticAIModelGateway.__new__(PydanticAIModelGateway)
    gw._model_id = "test"
    gw._agent = agent
    result = await gw.run(_inp())
    assert isinstance(result, Err)
    assert result.retryable is True
