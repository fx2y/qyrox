"""agentkit.spi — 4 stable SPI Protocol interfaces.

Plugin implementors target these; no concrete deps required.
All protocols are structural (typing.Protocol + runtime_checkable).
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class ToolProvider(Protocol):
    """Provides a list of callable tools to the agent."""

    id: str

    def list(self) -> list[Any]:
        """Return tool descriptors (schema-compatible dicts)."""
        ...

    def call(self, tool_id: str, args: Any) -> Any:
        """Invoke a tool by id with args dict; return result or raise."""
        ...


@runtime_checkable
class Executor(Protocol):
    """Runs a planning/execution cycle against a model."""

    id: str

    def run(self, plan: Any) -> Any:
        """Execute the plan; return result or raise."""
        ...


@runtime_checkable
class Store(Protocol):
    """Blob store abstraction for artifacts and traces."""

    id: str

    def put(self, key: str, blob: bytes) -> None:
        """Write blob at key; idempotent."""
        ...

    def get(self, key: str) -> bytes:
        """Read blob at key; raise KeyError if missing."""
        ...


@runtime_checkable
class TraceExporter(Protocol):
    """Exports run traces to an external sink."""

    id: str

    def export(self, run_id: str, trace: Any) -> None:
        """Export a trace; fire-and-forget is acceptable."""
        ...


__all__ = ["Executor", "Store", "ToolProvider", "TraceExporter"]
