"""runtime.agent — minimal deterministic agent runner."""

from __future__ import annotations

import uuid

from contracts.base import AgentInput, AgentOutput


def _normalize_prompt(prompt: str) -> str:
    return " ".join(prompt.split())


def run_agent(inp: AgentInput) -> AgentOutput:
    """Run a deterministic baseline agent with no external runtime dependencies."""
    run_id = str(uuid.uuid4())
    normalized = _normalize_prompt(inp.prompt)
    answer = f"echo: {normalized}" if normalized else "echo: (empty prompt)"
    return AgentOutput(run_id=run_id, answer=answer)
