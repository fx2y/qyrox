# ARCHITECTURE & DAG
Layers: `contracts` <- `runtime` <- `infra` <- `api`.
Rule: No circular/cross imports. `scripts/` excluded prod. Violations fail CI AST-walk check.
Errors: `Err` replaces exceptions at `infra->runtime` & `runtime->api` boundaries. Deterministic `Err` enables replay.
API: Sync `POST /runs` -> await `execute_run`. No queues. StatusDONE|ERR returned immediately.
