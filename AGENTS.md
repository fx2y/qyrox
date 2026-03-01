# Qyrox Agents Architecture
Ultra-opinionated, compounding backend framework.

## Directives
1. **DAG**: `contracts` <- `runtime` <- `infra` <- `api`. AST-enforced.
2. **Durability**: DBOS orchestrates execution & retries. Fail-closed logic.
3. **Idempotency**: Append-only DB. Semantic deduplication. Caller `run_id` parity.
4. **Tool Plane**: MCP isolates schemas/routing/execution. Strict limits.
5. **Determinism**: IO Freeze. Serial agent mode. Strict codec monopoly.

See `.codex/rules/` for implementation strictness.