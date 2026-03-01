# Execution & Orchestration
- **DBOS Retries**: Provider retries disabled (`_MAX_RETRIES=0`). DBOS orchestrates ALL retries. `DBOS.start_workflow_async`/`fork_workflow_async` in async seams. `handle.get_result()` MUST wrap in `wait_for`.
- **Commit Protocol**: 3-phase POST. Phase 3 (terminal status) faults -> HTTP 500. Deduplication relies on GIN `@>`.
- **Code Executors**: `ExecutorSelector` walks AST. Imports -> PTC, safe -> Monty. Monty restricted to `HOST_FUNCS`. PTC executes blank-line-delimited chunks inside `async def`.
- **Replay/Freeze**: Freeze-miss shape strictly `{answer:None,tool_calls:[],raw_json:None,err:pack_contract(...) }`. `from_node_idx` mapped via `PLAN_NODE_BASE_STEP`.
- **Budgeting**: `runtime/execution/budget.py`. Limits/usage cross-checked (model/code/tool). `trace.meta.cost` driven by verified usage; null costs = regression.
- **MCP Plane**: `select_tools` governs allowlist/budget/routing. Resolves via compressed `tool_index`. FastMCP tool lifespan dependencies injected via `ctx: Context` param (no ambient `mcp.get_context()`).