# Architecture & Topology
- **DAG Flow**: `contracts`(pure) <- `runtime`(logic) <- `infra`(adapters) <- `api`(glue). CI fails on violations. Scripts excluded from prod imports.
- **Python Env**: v3.12+ (PEP 695 type params, no `TypeVar`). `uv sync --frozen` only. `settings.py` overrides `.env`.
- **FastAPI DI**: `make_engine` at app lifespan -> `app.state.session_factory`. `Depends(get_session)` reads state. Avoid global test state.
- **Testing**: Async func-scoped `make_engine`. Clean DB preflight (skip if unready). Crash-resume proofs require `RUN_DBOS_KILL_HARNESS=1`. Worker readiness MUST poll loop/stderr PIPE (never `|| true`).
- **Data Model**: App DB + System DB. Event append uses `MAX(seq)+1`. Monotonic, no timestamp races.
- **Routing**: API routes = thin glue. Logic lives in `runtime/usecases/`. Operator output is JSONL stdout.