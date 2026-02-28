"""Structured logging: JSON formatter + run-context binding.

configure_logging() called once at app startup.
bind_run_context() returns a logger with run/step/tool ids in every message.
"""

from __future__ import annotations

import json
import logging
import sys
import time


class _JsonFormatter(logging.Formatter):
    """Emit one JSON object per log line for machine-readable tracing."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "ts": time.time(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        # propagate structured context bound via LoggerAdapter.extra
        for key in ("run_id", "step_id", "tool_call_id", "contract_id", "v"):
            if (val := getattr(record, key, None)) is not None:
                payload[key] = val
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload)


def configure_logging(level: int = logging.INFO) -> None:
    """Wire root logger to stdout with JSON formatter. Call once at startup."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(_JsonFormatter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)


def bind_run_context(
    run_id: str,
    *,
    step_id: str | None = None,
    tool_call_id: str | None = None,
    contract_id: str | None = None,
    v: int | None = None,
    name: str = "qyrox",
) -> logging.LoggerAdapter:  # type: ignore[type-arg]
    """Return a LoggerAdapter that injects correlation ids into every log record."""
    extra: dict[str, object] = {"run_id": run_id}
    if step_id is not None:
        extra["step_id"] = step_id
    if tool_call_id is not None:
        extra["tool_call_id"] = tool_call_id
    if contract_id is not None:
        extra["contract_id"] = contract_id
    if v is not None:
        extra["v"] = v
    return logging.LoggerAdapter(logging.getLogger(name), extra)
