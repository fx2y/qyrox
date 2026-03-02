"""runtime.agent — minimal agent runner using agentkit SPI."""

from __future__ import annotations

import uuid
from typing import cast

from agentkit.plugins import load
from agentkit.spi import Executor

from contracts.base import AgentInput, AgentOutput


def run_agent(inp: AgentInput) -> AgentOutput:
    """Run agent with discovered plugins; returns output."""
    executors = load("agentkit.executors")
    executor_cls = next(iter(executors.values()), None)

    run_id = str(uuid.uuid4())
    if executor_cls is not None:
        executor = cast(type[Executor], executor_cls)()
        result = executor.run({"prompt": inp.prompt, "run_id": run_id})
        answer = str(result) if result is not None else f"echo: {inp.prompt}"
    else:
        answer = f"echo: {inp.prompt}"

    return AgentOutput(answer=answer, run_id=run_id)
