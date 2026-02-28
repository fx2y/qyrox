# DB & LEDGER
Repo: Append-only ledger. `StepRepo` no `update_step`. Monotonic sequential idx.
ORM: Async SQLAlchemy. `make_engine` once per app lifespan (`app.state.session_factory`). No global engines.
Migrations: Alembic `env.py` reads `DATABASE_URL` > `alembic.ini`. Autogen relies on `infra.db.models.Base`.
Testing: Function-scoped `db_engine`. Async test = new loop. Rollback via `await session.rollback()`.
Blobs: `BlobStore` sinks audit trail. `ModelCallRecord` JSON. Mime `application/json;schema=model_call`.
