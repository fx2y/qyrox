# ARCHITECTURE & DAG (C2E)
Layers: `contracts` <- `runtime` <- `infra` <- `api`. Violations fail CI AST-walk.
`scripts/` excluded from pyright/prod. Ambiguous code belongs in `runtime/` until proven infra.

## Durability engine (C2+)
DBOS is the single durability layer. `api/main.py` order: `register_workflows()` → `DBOS()` → `lifespan: engine→_ctx.init()→DBOS.launch()→serve`. `DBOS.destroy(destroy_registry=False)` on shutdown.
Workflow ID = `run_id` (caller-supplied UUID). `SetWorkflowID(run_id)` enforces exactly-once submission.
Kill -9 mid-step: DBOS resumes from last completed step checkpoint automatically on restart.
Step args/returns: JSON primitives only (str/int/bool/dict/list/None). No ORM/session/gateway in step signatures.

## Error handling
`Err` replaces exceptions at `infra→runtime` and `runtime→api` boundaries. No exception propagates across layers.
DB failures fail closed (HTTP 500 / rollback). Env misconfig fails fast (HTTP 503 preflight).
Provider retries: `_MAX_RETRIES=0`; DBOS workflow retry is the single retry mechanism.

## Parallel policy
Serial tool execution by default (`sequential` mode). Parallel only after golden suite proves ordered-event equivalence.
