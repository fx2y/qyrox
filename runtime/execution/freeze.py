"""Freeze I/O helpers: stable call_key for read-through cache (io_freeze table).

call_key = sha256(json({kind, args})) ensures deterministic replay without touching
live side-effect surfaces. Used by DBOS steps and runner for freeze/fork replay fidelity.

Namespacing: call_key always prefixes with kind, so model/tool/code/subcall keys never collide.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping


def call_key(kind: str, args: Mapping[str, object]) -> str:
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
    live_fn: object,  # async callable → result
    *,
    run_id: str,
    step_idx: int = 0,
) -> object:
    """Freeze oracle: return stored hit in 'frozen' mode; call live_fn otherwise.

    freeze_store: IoFreezeStore port (runtime/ports/store.py).
    live_fn: async zero-arg callable that produces the live result.
    Returns freeze hit (if frozen) or freeze_miss_envelope(); never raw None in frozen mode.
    """
    from contracts.base import StoredEnvelope
    from contracts.errors import Err

    def _unpack(hit_obj: object) -> object:
        if isinstance(hit_obj, StoredEnvelope):
            body = hit_obj.body
            if isinstance(body, dict) and "value" in body:
                return body["value"]
            return body
        return hit_obj

    hit = await freeze_store.get_freeze(run_id, step_idx, key)  # type: ignore[attr-defined]
    if isinstance(hit, Err):
        return freeze_miss_envelope(key)

    if mode == "frozen":
        if hit is None:
            return freeze_miss_envelope(key)
        return _unpack(hit)
    if hit is not None:
        return _unpack(hit)

    result = await live_fn()  # type: ignore[operator]
    envelope = StoredEnvelope(schema_id="freeze.node_result", schema_v=1, body={"value": result})
    put_res = await freeze_store.put_freeze(run_id, step_idx, key, envelope)  # type: ignore[attr-defined]
    if isinstance(put_res, Err):
        return freeze_miss_envelope(key)
    return result


def subcall_key(prompt: str) -> str:
    """Stable freeze key for a subcall (map/reduce LLM call). Namespace: 'subcall'.

    Deterministic: same prompt → same 32-char hex key. No collision with model/tool keys.
    """
    return call_key("subcall", {"prompt": prompt})


async def freeze_get_subcall(
    freeze_store: object,  # IoFreezeStore port
    run_id: str,
    key: str,
) -> str | None:
    """Return frozen subcall output string, or None on cache miss.

    Reads from io_freeze table at step_idx=0 (subcall namespace is flat per run_id+key).
    """
    from contracts.base import StoredEnvelope

    hit = await freeze_store.get_freeze(run_id, 0, key)  # type: ignore[attr-defined]
    if hit is None:
        return None
    if isinstance(hit, StoredEnvelope):
        return hit.body.get("output")  # type: ignore[return-value]
    return None


async def freeze_put_subcall(
    freeze_store: object,  # IoFreezeStore port
    run_id: str,
    key: str,
    output: str,
) -> None:
    """Persist a subcall output string in the freeze store.

    Idempotent: IoFreezeRepo ignores duplicate writes (unique PK guard).
    """
    from contracts.base import StoredEnvelope

    envelope = StoredEnvelope(schema_id="subcall.freeze", schema_v=1, body={"output": output})
    await freeze_store.put_freeze(run_id, 0, key, envelope)  # type: ignore[attr-defined]
