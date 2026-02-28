"""normalize_input: pure step0 function. No I/O; no provider imports."""

from contracts.agent import RunInput


def normalize_input(inp: RunInput) -> RunInput:
    """Return normalized RunInput for step0. Deterministic, no side effects."""
    # Currently identity; extend here for input sanitization/trimming in C2C+.
    return inp
