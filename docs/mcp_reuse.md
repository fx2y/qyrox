# OpenAPI → MCP Reuse Policy

## Rule

> If an internal API surface already has an OpenAPI spec, **generate** an MCP server from it rather than hand-writing adapters. Only handwrite an MCP server when the tool needs agent-specific ergonomics that generation cannot express.

## Rationale

- OpenAPI→MCP generators (e.g. Speakeasy, `mcp-openapi-proxy`) preserve tool names, descriptions, and schema without drift.
- Hand-wrapped servers diverge from the real API over time; generated servers auto-track schema changes.
- Agent ergonomics (shorter names, richer descriptions, union schemas) are a valid exception; add a thin wrapper over the generated server.

## Decision Matrix

| API surface | Has OpenAPI? | Generate MCP? | When to handwrite |
|---|---|---|---|
| Internal FastAPI route (`/runs`, `/events`) | ✓ | Yes | Never (no special agent ergonomics needed) |
| External REST API with OpenAPI | ✓ | Yes | Only if tool description quality is poor |
| Stateful protocol (DB, git) | ✗ | No | Always handwrite |
| Lookup/search (Wikipedia, Slack) | ✗ | No | Handwrite with short, precise names |

## Pilot: Internal `/runs` API as MCP server

The `/runs` FastAPI route already exposes an OpenAPI spec at `/openapi.json`.
An MCP server can be generated with:

```sh
# Using mcp-openapi-proxy (example):
uvx mcp-openapi-proxy --openapi http://localhost:8000/openapi.json --name qyrox_runs
```

This exposes `POST /runs`, `GET /runs/{id}`, and SSE `/runs/{id}/events` as MCP tools
with no duplication of schema or description.

## What NOT to do

- **Never** duplicate request/response schemas in an MCP server when the FastAPI route already defines them.
- **Never** handwrite MCP input schemas for routes that have Pydantic models; let the OpenAPI generator extract them.
- **Never** keep two descriptions in sync (route docstring + MCP tool description); the generator unifies them.

## Linting

All MCP tool definitions (generated or hand-written) **must** pass `scripts/lint_tools.py`:

```sh
make lint-tools
```

Generated servers should be linted as part of the generation pipeline, not after the fact.
