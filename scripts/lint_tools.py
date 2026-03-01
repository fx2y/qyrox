#!/usr/bin/env python3
"""Tool description linter: validates MCP tool metadata quality.

Rules (spec C3C.1):
  1. Name must contain '.' or '_' (namespace hygiene).
  2. Description present and under 400 chars.
  3. inputSchema must be present (not None/empty dict is OK if no args).
  4. If inputSchema has properties, each property should have a 'type' field.
  5. Name must not contain spaces.

Exit 0 if all tools pass; exit 1 with diagnostics on any failure.
Usage:
    python scripts/lint_tools.py <tool_json_file>
    python scripts/lint_tools.py --stdin  (reads JSON list from stdin)
"""

from __future__ import annotations

import json
import sys


def lint_tool(tool: dict) -> list[str]:
    """Return list of lint errors for a single tool dict.

    Expects keys: name, description (str), inputSchema (dict).
    Returns [] if the tool passes all rules.
    """
    errors: list[str] = []
    name = tool.get("name", "")
    desc = tool.get("description") or tool.get("desc") or ""
    schema = tool.get("inputSchema")
    if schema is None:
        schema = tool.get("input_schema")

    # Rule 1: namespace hygiene
    if not name:
        errors.append("name: missing")
    elif " " in name:
        errors.append(f"name {name!r}: must not contain spaces")
    elif "." not in name and "_" not in name:
        errors.append(f"name {name!r}: must contain '.' or '_' for namespace")

    # Rule 2: description
    if not desc:
        errors.append(f"tool {name!r}: description missing")
    elif len(desc) >= 400:
        errors.append(f"tool {name!r}: description too long ({len(desc)} chars >= 400)")

    # Rule 3: schema presence
    if schema is None:
        errors.append(f"tool {name!r}: inputSchema missing")
    elif isinstance(schema, dict):
        # Rule 4: property type hygiene
        props = schema.get("properties") or {}
        for prop_name, prop_schema in props.items():
            if isinstance(prop_schema, dict) and "type" not in prop_schema:
                errors.append(f"tool {name!r}: property {prop_name!r} missing 'type'")

    return errors


def lint_tools(tools: list[dict]) -> dict[str, list[str]]:
    """Lint a list of tool dicts; return {tool_name: [errors]}."""
    return {t.get("name", f"<unnamed:{i}>"): lint_tool(t) for i, t in enumerate(tools)}


def main(argv: list[str]) -> int:
    if "--stdin" in argv:
        raw = sys.stdin.read()
        if not raw.strip():
            print("OK: 0 tool(s) — stdin empty, nothing to lint")
            return 0
    elif len(argv) >= 2 and argv[1] not in ("--help", "-h"):
        with open(argv[1]) as f:
            raw = f.read()
    else:
        print(__doc__)
        return 0

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        print(f"ERROR: invalid JSON: {exc}", file=sys.stderr)
        return 1

    tools: list[dict] = data if isinstance(data, list) else [data]
    results = lint_tools(tools)

    failures = {name: errs for name, errs in results.items() if errs}
    if not failures:
        print(f"OK: {len(tools)} tool(s) passed all lint checks")
        return 0

    for name, errs in failures.items():
        for err in errs:
            print(f"LINT {name}: {err}", file=sys.stderr)
    print(f"\nFAIL: {len(failures)}/{len(tools)} tool(s) failed lint", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
