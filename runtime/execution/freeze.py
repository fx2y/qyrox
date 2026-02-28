"""Freeze I/O helpers: stable call_key for read-through cache (io_freeze table).

call_key = sha256(json({kind, args})) ensures deterministic replay without touching
live side-effect surfaces. Used by DBOS steps for freeze/fork replay fidelity.
"""

from __future__ import annotations

import hashlib
import json


def call_key(kind: str, args: dict[str, object]) -> str:
    """Stable 32-char hex key: sha256(json-sorted kind+args). Deterministic across processes."""
    raw = json.dumps({"kind": kind, "args": args}, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()[:32]
