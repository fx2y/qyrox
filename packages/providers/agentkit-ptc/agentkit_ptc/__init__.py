"""agentkit_ptc — PTC chunked Executor SPI wrapper.

Thin facade over infra.executor.ptc_runner; implements agentkit.spi.Executor.
Loaded via entry point: agentkit.executors -> ptc
"""

from __future__ import annotations

from typing import Any


class PTCExecutor:
    """Wraps infra.executor.ptc_runner to satisfy agentkit.spi.Executor."""

    id: str = "ptc"

    def run(self, plan: Any) -> Any:
        """Delegate to infra.executor.ptc_runner via _opt; raises if deps not installed."""
        from collections.abc import Callable

        from agentkit._opt import _opt

        run_ptc: Callable[..., Any] = _opt("infra.executor.ptc_runner:run_ptc")  # type: ignore[assignment]
        return run_ptc(plan)


__all__ = ["PTCExecutor"]
