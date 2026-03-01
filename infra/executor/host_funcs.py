"""Host function allowlist for MontyExecutor sandbox.

HOST_FUNCS: fixed tuple of permitted host function names.
HostFuncSpec: typed descriptor per function (name, arg schema, return schema).
call_host: allowlist-enforced dispatch; unknown names → Err without side effects.
"""

from __future__ import annotations

from typing import Any

from contracts.errors import Blame, Err, Kind

# Only these names may be invoked as host functions inside the Monty sandbox.
HOST_FUNCS: tuple[str, ...] = ("tool", "blob_get", "emit", "budget")


class HostFuncSpec:
    """Descriptor for one allowed host function.

    name: must be in HOST_FUNCS.
    required_args: set of required kwarg names; missing → Err(VALIDATION).
    """

    __slots__ = ("name", "required_args")

    def __init__(self, name: str, required_args: frozenset[str] = frozenset()) -> None:
        if name not in HOST_FUNCS:
            raise ValueError(f"HostFuncSpec: {name!r} not in HOST_FUNCS allowlist")
        self.name = name
        self.required_args = required_args


# Registry of defined host func specs (used by allowlist guard)
_REGISTRY: dict[str, HostFuncSpec] = {
    "tool": HostFuncSpec("tool", frozenset({"name", "args"})),
    "blob_get": HostFuncSpec("blob_get", frozenset({"uri"})),
    "emit": HostFuncSpec("emit", frozenset({"event"})),
    "budget": HostFuncSpec("budget", frozenset()),
}


async def call_host(
    name: str,
    kwargs: dict[str, object],
    impl: dict[str, Any],  # name→async callable
) -> dict[str, object] | Err:
    """Allowlist-enforced host function dispatch.

    Unknown name → Err(VALIDATION, retryable=False) without any side effects.
    Missing required arg → Err(VALIDATION, retryable=False).
    Delegates to impl[name](**kwargs) for allowed functions.
    """
    spec = _REGISTRY.get(name)
    if spec is None:
        return Err(
            kind=Kind.VALIDATION,
            retryable=False,
            blame=Blame.USER,
            msg=f"host func {name!r} not in allowlist {HOST_FUNCS}",
        )
    missing = spec.required_args - kwargs.keys()
    if missing:
        return Err(
            kind=Kind.VALIDATION,
            retryable=False,
            blame=Blame.USER,
            msg=f"host func {name!r} missing required args: {sorted(missing)}",
        )
    fn = impl.get(name)
    if fn is None:
        return Err(
            kind=Kind.VALIDATION,
            retryable=False,
            blame=Blame.SYS,
            msg=f"host func {name!r} has no implementation registered",
        )
    try:
        result = await fn(**kwargs)
        return result if isinstance(result, dict) else {"result": result}
    except Exception as exc:
        return Err(
            kind=Kind.UNKNOWN,
            retryable=True,
            blame=Blame.SYS,
            msg=f"host func {name!r} raised: {exc}",
        )
