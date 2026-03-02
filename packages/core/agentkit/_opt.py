"""agentkit._opt — lazy optional-import helper.

Keeps core importable without extras installed.
Usage:
    MontyExecutor = _opt("infra.executor.monty_runner:MontyExecutor")
"""

from __future__ import annotations


def _opt(import_path: str) -> object:
    """Lazy-import *import_path* ('module:symbol'); raise actionable RuntimeError on failure."""
    try:
        mod_name, sym = import_path.rsplit(":", 1)
        mod = __import__(mod_name, fromlist=[sym])
        return getattr(mod, sym)
    except Exception as exc:
        raise RuntimeError(
            f"Missing optional dependency for '{import_path}'. "
            "Install the required extra, e.g. pip install agentkit-core[mcp]"
        ) from exc


__all__ = ["_opt"]
