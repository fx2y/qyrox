"""Freeze I/O helpers: stable call_key for read-through cache (io_freeze table).

call_key = sha256(json({kind, args})) ensures deterministic replay without touching
live side-effect surfaces. Used by DBOS steps and runner for freeze/fork replay fidelity.

Namespacing: call_key always prefixes with kind, so model/tool/code/subcall keys never collide.
"""

from __future__ import annotations

import hashlib
import json


def call_key(kind: str, args: dict[str, object]) -> str:
    """Stable 32-char hex key: sha256(json-sorted {kind, args}). Deterministic across processes.

    kind prefix ensures no key collision across node types (model/tool/code/subcall).
    """
    raw = json.dumps({"kind": kind, "args": args}, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def freeze_miss_envelope(key: str = "") -> dict[str, object]:
    """Return a full result-shape envelope for a freeze cache miss.

    Callers (model/code/tool steps) use this to preserve result shape invariant:
    never KeyError or branch divergence on cache miss — always a well-typed dict.
    key: the missing cache key (included for operator diagnostics).
    """
    from contracts.codec import pack_contract
    from contracts.errors import Blame, Err, Kind

    err = Err(
        kind=Kind.UNKNOWN,
        retryable=False,
        blame=Blame.SYS,
        msg=f"freeze miss: key={key!r}",
    )
    # Return full result envelope shape (matches live path): answer+tool_calls+raw_json+err
    return {"answer": None, "tool_calls": [], "raw_json": None, "err": pack_contract(err)}


async def maybe_frozen(
    mode: str,
    key: str,
    freeze_store: object,  # IoFreezeStore-compatible; avoid circular import
    live_fn: object,       # async callable → result
) -> object:
    """Freeze oracle: return stored hit in 'frozen' mode; call live_fn otherwise.

    freeze_store: IoFreezeStore port (runtime/ports/store.py).
    live_fn: async zero-arg callable that produces the live result.
    Returns freeze hit (if frozen) or freeze_miss_envelope(); never raw None in frozen mode.
    """
    hit = await freeze_store.get_freeze(key, 0, key)  # type: ignore[attr-defined]
    if mode == "frozen":
        if hit is None:
            return freeze_miss_envelope(key)
        return hit
    return hit if hit is not None else await live_fn()  # type: ignore[operator]
