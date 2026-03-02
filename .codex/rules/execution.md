# Execution & Orchestration
- **DBOS**: Zero provider retries. Singleton-per-name DBOSAgent cache prevents 500s.
- **Commits**: 3-phase POST. DB status faults -> 500. 422 on replay/fork `run_id` mismatches before model checks.
- **Executors**: `ExecutorSelector` AST-routes. Imports -> PTC (artifact checkpoint resume), safe -> Monty.
- **Freeze**: `from_node_idx` maps via `PLAN_NODE_BASE_STEP`. Step_idx=0 flat namespace.
- **Limits**: Cross-checked limits (model/code/tool). Gateway enforces bounds -> `Err(model)` on exhaust.
- **Env**: `env.local.sh` auto-heals `POSTGRES_PORT` collisions. DBOS system DB MUST use `postgresql://` (no `+asyncpg`).
