"""FastAPI app factory with lifespan-managed DB engine and DBOS launch.

DBOS initialization order (required by Starlette middleware constraint):
  1. DBOS(config=..., fastapi=app) in create_app() → registers middleware before any ASGI call
  2. DBOS.launch() in lifespan → connects to system DB and starts background workers
  3. DBOS.destroy() in lifespan teardown
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from api.deps import get_settings
from api.routes import events, health, runs, steps
from infra.db.engine import make_engine, make_session_factory
from infra.dbos.config import DBOSConfigError, build_dbos_config
from infra.logging import configure_logging
from infra.settings import load_dotenv


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()

    if getattr(app.state, "dbos_enabled", False):
        from dbos import DBOS

        DBOS.launch()

    # App DB engine (separate from DBOS's own pool)
    engine = make_engine(settings.database_url)
    app.state.engine = engine
    app.state.session_factory = make_session_factory(engine)

    yield

    await engine.dispose()
    if getattr(app.state, "dbos_enabled", False):
        from dbos import DBOS

        DBOS.destroy()


def create_app() -> FastAPI:
    load_dotenv()
    configure_logging()
    settings = get_settings()

    app = FastAPI(title="agent-runtime", lifespan=lifespan)
    app.include_router(health.router)
    app.include_router(runs.router)
    app.include_router(steps.router)
    app.include_router(events.router)

    # DBOS middleware must be added before first ASGI call (Starlette constraint).
    # Skip gracefully if config is invalid (test/dev environments without system DB).
    try:
        dbos_cfg = build_dbos_config(settings)
        import infra.dbos.workflows as _  # noqa: F401

        from dbos import DBOS

        DBOS(config=dbos_cfg, fastapi=app)
        app.state.dbos_enabled = True
    except DBOSConfigError:
        app.state.dbos_enabled = False

    return app


app = create_app()
