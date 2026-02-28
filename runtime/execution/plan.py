"""Pure deterministic planner: normalize + build_plan. No I/O; testable standalone."""

from __future__ import annotations

from contracts.agent import RunInput
from runtime.steps.normalize import normalize_input


def build_plan(inp: RunInput) -> RunInput:
    """Deterministic pre-processing. Returns normalized RunInput for workflow execution."""
    return normalize_input(inp)
