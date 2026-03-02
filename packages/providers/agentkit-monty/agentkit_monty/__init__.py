"""agentkit_monty — Monty sandbox Executor SPI wrapper.

Thin facade over infra.executor.monty_runner; implements agentkit.spi.Executor.
Loaded via entry point: agentkit.executors -> monty
"""

from __future__ import annotations

from typing import Any


class MontyExecutor:
    """Wraps infra.executor.monty_runner to satisfy agentkit.spi.Executor."""

    id: str = "monty"

    def run(self, plan: Any) -> Any:
        """Delegate to infra.executor.monty_runner via _opt; raises if monty not installed."""
        from collections.abc import Callable

        from agentkit._opt import _opt

        run_monty: Callable[..., Any] = _opt("infra.executor.monty_runner:run_monty")  # type: ignore[assignment]
        return run_monty(plan)


__all__ = ["MontyExecutor"]
