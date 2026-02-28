"""MCP registry cache: tools/list cache keyed by schema hash + Pydantic arg validation.

ToolRegistryCache:
  - Caches list[ToolRow] per server keyed by sha256[:16] of the tools/list response.
  - Compiles inputSchema → Pydantic model for pre-call validation.
  - Refresh invalidates cache and reconnects.

Schema hash function:
  jhash(x) = sha256(json.dumps(x, sort_keys=True))[:16]
  Used as cache key: same capabilities hash → same compiled models.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from pydantic import BaseModel, create_model

from contracts.codec import pack_contract, validate_schema_args
from contracts.errors import Kind
from contracts.tool_error import ToolErr
from contracts.tool_registry import ToolRow

# ─── hash utility ─────────────────────────────────────────────────────────────


def jhash(x: object) -> str:
    """SHA256[:16] of JSON-serialized x (sort_keys=True). Stable cache key."""
    raw = json.dumps(x, sort_keys=True, default=str).encode()
    return hashlib.sha256(raw).hexdigest()[:16]


# ─── schema → Pydantic model compiler ─────────────────────────────────────────


def model_from_schema(name: str, schema: dict[str, object]) -> type[BaseModel]:
    """Compile a JSON-schema dict into a Pydantic BaseModel for arg validation.

    Supports: object type with string/integer/number/boolean/array properties.
    Falls back to a permissive model (all fields optional[Any]) for unknown shapes.

    Compiled model is ephemeral (not for storage); used for pre-call validation only.
    """
    props: dict[str, object] = {}
    if isinstance(schema, dict):
        props = schema.get("properties") or {}  # type: ignore[assignment]
    required: list[str] = []
    if isinstance(schema, dict):
        req = schema.get("required", [])
        if isinstance(req, list):
            required = req

    _PY_TYPES: dict[str, type] = {
        "string": str,
        "integer": int,
        "number": float,
        "boolean": bool,
        "array": list,
        "object": dict,
    }

    fields: dict[str, Any] = {}
    for field_name, field_schema in props.items():
        if not isinstance(field_schema, dict):
            fields[field_name] = (Any, None)
            continue
        json_type = field_schema.get("type", "string")
        py_type = _PY_TYPES.get(str(json_type), Any)
        if field_name in required:
            fields[field_name] = (py_type, ...)
        else:
            fields[field_name] = (py_type | None, None)

    if not fields:
        # No schema info: create a pass-through model
        return create_model(name)

    return create_model(name, **fields)


# ─── registry cache ────────────────────────────────────────────────────────────


class ToolRegistryCache:
    """Caches tools/list results by schema hash; compiles arg validators on first fetch.

    Thread-safe: cache mutations use simple dict assignment (GIL-protected for CPython).
    For multi-process setups, use a shared Redis-backed cache in a future cycle.
    """

    def __init__(self) -> None:
        # server → (schema_hash, list[ToolRow])
        self._rows: dict[str, tuple[str, list[ToolRow]]] = {}
        # server+tool_name → compiled Pydantic model
        self._validators: dict[str, type[BaseModel]] = {}

    def _cache_key(self, server: str, tool_name: str) -> str:
        return f"{server}::{tool_name}"

    def put(self, server: str, rows: list[ToolRow]) -> str:
        """Store tool rows for server; returns the schema hash used as cache key."""
        payload = [pack_contract(r) for r in rows]
        key = jhash(payload)
        self._rows[server] = (key, rows)
        # Compile validators for each tool
        for row in rows:
            ck = self._cache_key(server, row.name)
            self._validators[ck] = model_from_schema(row.name, row.input_schema)
        return key

    def get(self, server: str) -> list[ToolRow] | None:
        """Return cached rows for server, or None if not cached."""
        entry = self._rows.get(server)
        return entry[1] if entry else None

    def get_schema_hash(self, server: str) -> str | None:
        """Return the schema hash for the currently cached server tools."""
        entry = self._rows.get(server)
        return entry[0] if entry else None

    def get_validator(self, server: str, tool_name: str) -> type[BaseModel] | None:
        """Return compiled Pydantic arg model for tool, or None if not cached."""
        return self._validators.get(self._cache_key(server, tool_name))

    def validate_args(
        self,
        server: str,
        tool_name: str,
        args: dict[str, object],
    ) -> dict[str, object] | ToolErr:
        """Validate args against compiled model; return cleaned dict or ToolErr."""
        validator = self.get_validator(server, tool_name)
        if validator is None:
            return ToolErr(
                kind=Kind.TOOL,
                server=server,
                tool=tool_name,
                msg=f"no schema cached for {server}::{tool_name}; call refresh first",
            )
        try:
            cleaned = validate_schema_args(validator, args)
            return {k: v for k, v in cleaned.items() if v is not None}
        except Exception as exc:
            return ToolErr(
                kind=Kind.TOOL,
                server=server,
                tool=tool_name,
                msg=f"arg validation failed: {exc}",
            )

    def invalidate(self, server: str) -> None:
        """Remove all cached data for server."""
        self._rows.pop(server, None)
        prefix = f"{server}::"
        stale = [k for k in self._validators if k.startswith(prefix)]
        for k in stale:
            del self._validators[k]

    async def refresh_if_changed(
        self,
        session: object,
        server: str,
        prev_hash: str | None,
    ) -> tuple[list[ToolRow] | None, str]:
        """Poll tools/list; update cache only if hash changed.

        Returns (new_rows, new_hash) if changed; (None, prev_hash) if unchanged.
        session: an initialized MCP ClientSession.
        """
        from infra.mcp.client import list_tools as _list_tools

        rows_or_err = await _list_tools(session, server)  # type: ignore[arg-type]
        if isinstance(rows_or_err, ToolErr):
            # On error keep existing cache; return sentinel
            return None, prev_hash or ""
        rows: list[ToolRow] = rows_or_err
        new_hash = self.put(server, rows)
        if new_hash == prev_hash:
            return None, prev_hash or new_hash
        return rows, new_hash
