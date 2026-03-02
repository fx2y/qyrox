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

import re
import traceback
from contextvars import ContextVar
from dataclasses import dataclass

from pydantic import BaseModel
from pydantic_ai import Agent, ModelRetry
from pydantic_ai.exceptions import UnexpectedModelBehavior, UsageLimitExceeded
from pydantic_ai.usage import UsageLimits

from contracts.agent import RunInput, RunOutput
from contracts.base import ContractMeta
from contracts.codec import pack_contract
from contracts.errors import Blame, Err, Kind
from contracts.tool_error import ToolErr
from contracts.tool_lookup import LOOKUP_TOOL_ID, LookupResult, Query
from runtime.ports.model import RunResult, ToolCallInfo
from runtime.usecases.tool_plane import invoke_tool, select_tools

_OUTPUT_META = ContractMeta(id="agent", v=1)
_MAX_RETRIES = 0  # C2C: only DBOS step retry layer remains; provider retries are off
_MAX_MODEL_REQUESTS = 8  # prevent endless model/tool recursion loops
_MAX_TOOL_CALLS = 4  # guard live tool plane from unbounded model-directed loops
_TOOL_CALLS: ContextVar[list[ToolCallInfo] | None] = ContextVar("_TOOL_CALLS", default=None)
_RUN_ID: ContextVar[str | None] = ContextVar("_RUN_ID", default=None)


class _AgentOutput(BaseModel):
    """Internal pydantic model for agent output (no ContractModel frozen constraint)."""

    answer: str


class ModelGatewayConfigError(RuntimeError):
    """Raised when provider config is missing before constructing the live gateway."""


def ensure_model_gateway_config(
    *,
    model_id: str,
    openai_api_key: str | None,
    deepseek_api_key: str | None,
) -> None:
    """Fail fast with an operator-grade message instead of a provider stacktrace."""
    provider = model_id.split(":", 1)[0]
    if provider == "openai" and not openai_api_key:
        raise ModelGatewayConfigError(
            f"OPENAI_API_KEY is required for model_id {model_id}; set it in env or .env before POST /runs."
        )
    if provider == "deepseek" and not deepseek_api_key:
        raise ModelGatewayConfigError(
            f"DEEPSEEK_API_KEY is required for model_id {model_id}; set it in env or .env before POST /runs."
        )


@dataclass
class _TrackedAgentRun:
    result: RunOutput | Err
    raw_json: str | None = None
    tool_calls: tuple[ToolCallInfo, ...] = ()


def _capture_tool_call(info: ToolCallInfo) -> None:
    tool_calls = _TOOL_CALLS.get()
    if tool_calls is not None:
        tool_calls.append(info)


def _run_id_resolver() -> str | None:
    return _RUN_ID.get()


def _durable_agent_name(model_id: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", model_id).strip("_").lower()
    return f"qyrox_main_agent__{slug or 'default'}"


def _tool_payload(contract: Query | LookupResult) -> dict[str, object]:
    payload = pack_contract(contract)
    payload.pop("meta", None)
    return payload


def _tool_err_to_err(err: ToolErr) -> Err:
    return Err(
        kind=Kind.TOOL,
        retryable=err.retryable,
        blame=Blame.TOOL if err.is_content_err else Blame.SYS,
        msg=f"{err.server}:{err.tool}: {err.msg}",
    )


async def _run_agent(agent, inp: RunInput) -> _TrackedAgentRun:
    token = _TOOL_CALLS.set([])
    run_id_token = _RUN_ID.set(inp.run_id)
    try:
        limits = UsageLimits(
            request_limit=_MAX_MODEL_REQUESTS,
            tool_calls_limit=_MAX_TOOL_CALLS,
        )
        result = await agent.run(inp.user_text, usage_limits=limits)
        tool_calls = tuple(_TOOL_CALLS.get() or [])
        return _TrackedAgentRun(
            result=RunOutput(meta=_OUTPUT_META, answer=result.output.answer),  # type: ignore[union-attr]
            raw_json=result.all_messages_json().decode(),
            tool_calls=tool_calls,
        )
    except UsageLimitExceeded as exc:
        return _TrackedAgentRun(
            result=Err(
                kind=Kind.MODEL,
                retryable=False,
                blame=Blame.MODEL,
                msg=f"usage limits exceeded: {exc}",
                data={
                    "request_limit": _MAX_MODEL_REQUESTS,
                    "tool_calls_limit": _MAX_TOOL_CALLS,
                },
            )
        )
    except UnexpectedModelBehavior as exc:
        return _TrackedAgentRun(
            result=Err(
                kind=Kind.MODEL,
                retryable=False,
                blame=Blame.MODEL,
                msg=f"model retry budget exhausted: {exc}",
            )
        )
    except Exception as exc:
        msg = str(exc) or repr(exc) or exc.__class__.__name__
        tb = traceback.format_exc(limit=8)
        return _TrackedAgentRun(
            result=Err(
                kind=Kind.MODEL,
                retryable=True,
                blame=Blame.SYS,
                msg=msg,
                data={"exc_type": exc.__class__.__name__, "traceback": tb},
            )
        )
    finally:
        _RUN_ID.reset(run_id_token)
        _TOOL_CALLS.reset(token)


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
        name="qyrox_main_agent",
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
        from infra.mcp.runtime_adapters import (
            get_local_mcp_invoker,
            get_local_mcp_registry,
            get_rules_router,
        )

        @agent.tool_plain
        async def lookup(query: Query) -> LookupResult | Err:
            """Look up information via MCP route->select->invoke tool plane."""
            run_id = _RUN_ID.get() or "run-unknown"
            registry = get_local_mcp_registry()
            router = get_rules_router()
            invoker = get_local_mcp_invoker()
            selected = await select_tools(
                registry,
                router,
                run_id,
                0,
                query.q,
                servers=["wiki_lookup"],
                budget=1,
            )
            if isinstance(selected, ToolErr):
                result: LookupResult | Err = _tool_err_to_err(selected)
                _capture_tool_call(
                    ToolCallInfo(
                        tool_id=LOOKUP_TOOL_ID,
                        in_meta=query.meta,
                        in_payload=_tool_payload(query),
                        err=result,
                    )
                )
                return result
            if not selected:
                result = Err(
                    kind=Kind.TOOL,
                    retryable=False,
                    blame=Blame.SYS,
                    msg="lookup tool routing selected no tools",
                )
                _capture_tool_call(
                    ToolCallInfo(
                        tool_id=LOOKUP_TOOL_ID,
                        in_meta=query.meta,
                        in_payload=_tool_payload(query),
                        err=result,
                    )
                )
                return result

            target = selected[0]
            invoked = await invoke_tool(invoker, target.server, target.name, {"q": query.q})
            if isinstance(invoked, ToolErr):
                result = _tool_err_to_err(invoked)
                _capture_tool_call(
                    ToolCallInfo(
                        tool_id=f"{target.server}:{target.name}",
                        in_meta=query.meta,
                        in_payload=_tool_payload(query),
                        err=result,
                    )
                )
                return result

            hits_raw = invoked.get("hits")
            if isinstance(hits_raw, list):
                hits = [str(item) for item in hits_raw]
            else:
                text_hit = invoked.get("text")
                hits = [str(text_hit)] if isinstance(text_hit, str) and text_hit else []
            result = LookupResult(hits=hits)
            _capture_tool_call(
                ToolCallInfo(
                    tool_id=f"{target.server}:{target.name}",
                    in_meta=query.meta,
                    in_payload=_tool_payload(query),
                    out_meta=result.meta,
                    out_payload=_tool_payload(result),
                )
            )
            return result

    return agent


def _build_durable_runtime_agent(model_id: str, retries: int):
    from infra.dbos.agents import build_durable_agent

    base_agent: Agent[None, _AgentOutput] = build_agent(model_id, retries)
    return build_durable_agent(
        base_agent,
        name=_durable_agent_name(model_id),
        run_id_resolver=_run_id_resolver,
    )


def _can_use_dbos_agent() -> bool:
    """DBOSAgent.run() requires workflow context and is invalid inside a DBOS step."""
    try:
        from dbos._context import get_local_dbos_context
    except Exception:
        return False
    ctx = get_local_dbos_context()
    if ctx is None:
        return False
    return bool(ctx.is_workflow() and not ctx.is_step())


def prewarm_durable_agent(model_id: str, retries: int = _MAX_RETRIES) -> None:
    """Register the durable DBOS agent before DBOS.launch()."""
    _build_durable_runtime_agent(model_id, retries)


class PydanticAIModelGateway:
    """ModelGateway adapter: runtime calls run()/run_tracked(); all pydantic-ai types stay in infra."""

    def __init__(
        self,
        model_id: str = "openai:gpt-4.1-mini",
        retries: int = _MAX_RETRIES,
        *,
        run_id: str | None = None,
    ) -> None:
        self._model_id = model_id
        if run_id is not None and _can_use_dbos_agent():
            self._agent = _build_durable_runtime_agent(model_id, retries)  # type: ignore[assignment]
        else:
            self._agent = build_agent(model_id, retries)

    async def run(self, inp: RunInput) -> RunOutput | Err:
        """Execute typed model call. Returns RunOutput or durable Err; never raises."""
        return (await _run_agent(self._agent, inp)).result

    async def run_tracked(self, inp: RunInput) -> RunResult:
        """Run and capture tool call records from agent messages for step persistence."""
        tracked = await _run_agent(self._agent, inp)
        return RunResult(
            output=tracked.result,
            model_id=self._model_id,
            raw_json=tracked.raw_json,
            tool_calls=tracked.tool_calls,
        )

    async def run_with_capture(self, inp: RunInput) -> tuple[RunOutput | Err, str | None]:
        """Run and capture raw messages JSON for audit. Returns (result, raw_json_str | None)."""
        tracked = await _run_agent(self._agent, inp)
        return tracked.result, tracked.raw_json
