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


async def maybe_frozen(
    mode: str,
    key: str,
    freeze_store: object,  # IoFreezeStore-compatible; avoid circular import
    live_fn: object,       # async callable → result
) -> object:
    """Freeze oracle: return stored hit in 'frozen' mode; call live_fn otherwise.

    freeze_store: IoFreezeStore port (runtime/ports/store.py).
    live_fn: async zero-arg callable that produces the live result.
    Returns freeze hit (if frozen) or live result; never None in frozen mode.
    """
    hit = await freeze_store.get_freeze(key, 0, key)  # type: ignore[attr-defined]
    if mode == "frozen":
        if hit is None:
            from contracts.errors import Blame, Err, Kind

            return Err(
                kind=Kind.UNKNOWN,
                retryable=False,
                blame=Blame.SYS,
                msg=f"freeze miss: key={key!r}",
            )
        return hit
    return hit if hit is not None else await live_fn()  # type: ignore[operator]
