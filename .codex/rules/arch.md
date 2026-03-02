# Architecture, Topology & UI
- **DAG Flow**: `contracts`(pure)<-`runtime`(logic)<-`infra`(adapters)<-`api`(glue). CI enforced.
- **Agentkit & Plugins**: `agentkit-core` re-exports via SPI. Providers use thin facades. `load()` fails-fast on dup IDs. Lazy contract imports.
- **Python**: v3.12+ (PEP 695). `uv sync --frozen` only. Standard `pyright`. Scripts/MSW excluded from strict checks.
- **FastAPI**: App lifespan `make_engine` -> `app.state.session_factory`. `Depends(get_session)`.
- **Testing**: Async func-scoped DB. `TRUNCATE` ledger preflight. Kill-resume requires `RUN_DBOS_KILL_HARNESS=1`. `make ci` MUST NOT mutate (`fmt-check`).
- **Data Model**: App DB + System DB. List queries use keyset cursors + correlated subqs.
- **UI**: Next.js App Router, strict TS. Virtualize long lists (`react-virtual`). Generate clients/mocks via Orval.
