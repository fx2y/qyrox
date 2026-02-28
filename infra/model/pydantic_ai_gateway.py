"""PydanticAI model gateway adapter: wraps pydantic-ai Agent behind ModelGateway protocol.

build_agent() constructs a configured Agent with output_validator + retry budget.
PydanticAIModelGateway hides all provider-specific types from runtime.

NOTE: pydantic-ai 1.x API:
  - output_type  (not result_type)
  - output_validator  (not result_validator)
  - result.output  (not result.data)
  - retries=N means N retries (validator called N+1 times max)
  - UnexpectedModelBehavior raised when retries exhausted
"""

from __future__ import annotations

from pydantic import BaseModel
from pydantic_ai import Agent, ModelRetry
from pydantic_ai.exceptions import UnexpectedModelBehavior

from contracts.agent import RunInput, RunOutput
from contracts.base import ContractMeta
from contracts.errors import Blame, Err, Kind

_OUTPUT_META = ContractMeta(id="agent", v=1)

_MAX_RETRIES = 2


class _AgentOutput(BaseModel):
    """Internal pydantic model for agent output (no ContractModel frozen constraint)."""

    answer: str


def build_agent(
    model_id: str = "openai:gpt-4.1-mini",
    retries: int = _MAX_RETRIES,
    *,
    model: object | None = None,
) -> Agent[None, _AgentOutput]:
    """Construct a pydantic-ai Agent with semantic output validator and retry budget.

    Pass model= directly for test doubles (FunctionModel, TestModel).
    """
    _model = model if model is not None else model_id
    agent: Agent[None, _AgentOutput] = Agent(
        _model,  # type: ignore[arg-type]
        output_type=_AgentOutput,
        retries=retries,
        instructions="You are a helpful assistant. Always provide a meaningful answer.",
    )

    @agent.output_validator
    async def _validate_output(ctx, out: _AgentOutput) -> _AgentOutput:
        if not out.answer or len(out.answer.strip()) < 3:
            raise ModelRetry("answer is too short or empty; provide a complete response")
        return out

    return agent


class PydanticAIModelGateway:
    """ModelGateway adapter: runtime calls run(); all pydantic-ai types stay in infra."""

    def __init__(self, model_id: str = "openai:gpt-4.1-mini", retries: int = _MAX_RETRIES) -> None:
        self._model_id = model_id
        self._agent: Agent[None, _AgentOutput] = build_agent(model_id, retries)

    async def run(self, inp: RunInput) -> RunOutput | Err:
        """Execute typed model call. Returns RunOutput or durable Err; never raises."""
        try:
            result = await self._agent.run(inp.user_text)
            return RunOutput(meta=_OUTPUT_META, answer=result.output.answer)  # type: ignore[union-attr]
        except UnexpectedModelBehavior as exc:
            return Err(
                kind=Kind.MODEL,
                retryable=False,
                blame=Blame.MODEL,
                msg=f"model retry budget exhausted: {exc}",
            )
        except Exception as exc:
            return Err(
                kind=Kind.MODEL,
                retryable=True,
                blame=Blame.SYS,
                msg=str(exc),
            )

    async def run_with_capture(self, inp: RunInput) -> tuple[RunOutput | Err, str | None]:
        """Run and capture raw messages JSON for audit. Returns (result, raw_json_str | None)."""
        try:
            result = await self._agent.run(inp.user_text)
            raw = result.all_messages_json().decode()
            return RunOutput(meta=_OUTPUT_META, answer=result.output.answer), raw  # type: ignore[union-attr]
        except UnexpectedModelBehavior as exc:
            return (
                Err(kind=Kind.MODEL, retryable=False, blame=Blame.MODEL, msg=str(exc)),
                None,
            )
        except Exception as exc:
            return Err(kind=Kind.MODEL, retryable=True, blame=Blame.SYS, msg=str(exc)), None
