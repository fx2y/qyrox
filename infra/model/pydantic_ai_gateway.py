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

import json

from pydantic import BaseModel
from pydantic_ai import Agent, ModelRetry
from pydantic_ai.exceptions import UnexpectedModelBehavior
from pydantic_ai.messages import ModelMessage, ToolCallPart, ToolReturnPart

from contracts.agent import RunInput, RunOutput
from contracts.base import ContractMeta
from contracts.errors import Blame, Err, Kind
from runtime.ports.model import RunResult, ToolCallInfo

_OUTPUT_META = ContractMeta(id="agent", v=1)
_MAX_RETRIES = 2


class _AgentOutput(BaseModel):
    """Internal pydantic model for agent output (no ContractModel frozen constraint)."""

    answer: str


def _extract_tool_calls(messages: list[ModelMessage]) -> list[ToolCallInfo]:
    """Extract ToolCallPart→ToolReturnPart pairs from all agent messages."""
    by_id: dict[str, ToolCallInfo] = {}
    for msg in messages:
        for part in msg.parts:
            if isinstance(part, ToolCallPart):
                try:
                    payload: dict[str, object] = json.loads(
                        part.args if isinstance(part.args, str) else json.dumps(part.args)
                    )
                except Exception:
                    payload = {}
                by_id[part.tool_call_id] = ToolCallInfo(
                    tool_name=part.tool_name,
                    in_payload=payload,
                )
            elif isinstance(part, ToolReturnPart) and part.tool_call_id in by_id:
                by_id[part.tool_call_id].out_payload = {"content": part.content}
    return list(by_id.values())


def build_agent(
    model_id: str = "openai:gpt-4.1-mini",
    retries: int = _MAX_RETRIES,
    *,
    model: object | None = None,
    with_lookup: bool = True,
) -> Agent[None, _AgentOutput]:
    """Construct a pydantic-ai Agent with semantic output validator, retry budget, and lookup tool.

    Pass model= directly for test doubles (FunctionModel, TestModel).
    with_lookup=False omits the tool (useful for unit tests that don't need it).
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

    if with_lookup:
        from infra.tools.lookup import lookup as _lookup

        @agent.tool_plain
        async def lookup(q: str) -> str:
            """Look up information by query string. Returns ranked result strings."""
            result = await _lookup(q)
            if isinstance(result, Err):
                return f"error: {result.msg}"
            return "; ".join(result.hits)

    return agent


class PydanticAIModelGateway:
    """ModelGateway adapter: runtime calls run()/run_tracked(); all pydantic-ai types stay in infra."""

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
            return Err(kind=Kind.MODEL, retryable=True, blame=Blame.SYS, msg=str(exc))

    async def run_tracked(self, inp: RunInput) -> RunResult:
        """Run and capture tool call records from agent messages for step persistence."""
        try:
            result = await self._agent.run(inp.user_text)
            tool_calls = _extract_tool_calls(result.all_messages())
            output = RunOutput(meta=_OUTPUT_META, answer=result.output.answer)  # type: ignore[union-attr]
            return RunResult(output=output, tool_calls=tool_calls)
        except UnexpectedModelBehavior as exc:
            err = Err(
                kind=Kind.MODEL,
                retryable=False,
                blame=Blame.MODEL,
                msg=f"model retry budget exhausted: {exc}",
            )
            return RunResult(output=err)
        except Exception as exc:
            return RunResult(
                output=Err(kind=Kind.MODEL, retryable=True, blame=Blame.SYS, msg=str(exc))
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
