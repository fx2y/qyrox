"""FastAPI app factory with lifespan-managed DB engine and DBOS launch.

Kill-safe restart protocol (required by Starlette middleware constraint):
  1. DBOS(config=..., fastapi=app) in create_app() → registers middleware before any ASGI call
  2. register_workflows() imports workflow modules → @DBOS.workflow/@DBOS.step decorators fire
  3. Engine + session_factory + _ctx.init() in lifespan BEFORE DBOS.launch()
  4. DBOS.launch() → connects system DB, starts background workers, resumes pending workflows
  5. DBOS.destroy(destroy_registry=False) preserves registry for test re-use
  6. engine.dispose() cleans app DB pool

On kill -9: DBOS system DB retains workflow checkpoint; restart replays from last step.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from api.deps import get_settings
from api.routes import events, health, runs, steps
from infra.db.engine import make_engine, make_session_factory
from infra.dbos.config import build_dbos_config
from infra.logging import configure_logging
from infra.settings import load_dotenv


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()

    # App DB engine (asyncpg pool; separate from DBOS's own psycopg pool)
    engine = make_engine(settings.database_url)
    app.state.engine = engine
    session_factory = make_session_factory(engine)
    app.state.session_factory = session_factory

    # Initialize module-level context BEFORE DBOS.launch() so steps can use it on replay
    from infra.dbos import _ctx as dbos_ctx

    dbos_ctx.init(session_factory)

    if getattr(app.state, "dbos_enabled", False):
        # Pre-register durable agent wrappers before DBOS launch to avoid late registration warnings.
        from infra.model.pydantic_ai_gateway import prewarm_durable_agent

        prewarm_durable_agent(settings.model_id)
        from dbos import DBOS

        DBOS.launch()

    yield

    await engine.dispose()
    if getattr(app.state, "dbos_enabled", False):
        from dbos import DBOS

        # destroy_registry=False preserves @DBOS.workflow registrations across test cycles
        DBOS.destroy(destroy_registry=False)


def create_app() -> FastAPI:
    load_dotenv()
    configure_logging()
    settings = get_settings()

    app = FastAPI(title="agent-runtime", lifespan=lifespan)
    app.include_router(health.router)
    app.include_router(runs.router)
    app.include_router(steps.router)
    app.include_router(events.router)

    from api.routes import runs_admin

    app.include_router(runs_admin.router)

    # DBOS middleware must be added before first ASGI call (Starlette constraint).
    # Config errors fail fast during app construction.
    dbos_cfg = build_dbos_config(settings)
    from dbos import DBOS

    from infra.dbos import register_workflows

    # Register workflow modules BEFORE DBOS constructor (decorator-time registration)
    register_workflows()
    DBOS(config=dbos_cfg, fastapi=app)
    app.state.dbos_enabled = True

    return app


app = create_app()
