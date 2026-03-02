"""contracts.base — minimal contract models for generated project."""

from __future__ import annotations

from pydantic import BaseModel


class AgentInput(BaseModel, frozen=True, extra="forbid"):
    prompt: str


class AgentOutput(BaseModel, frozen=True, extra="forbid"):
    answer: str
    run_id: str
