"""FastAPI app factory with lifespan-managed DB engine."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from api.deps import get_settings
from api.routes import events, health, runs, steps
from infra.db.engine import make_engine, make_session_factory
from infra.logging import configure_logging


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    settings = get_settings()
    engine = make_engine(settings.database_url)
    app.state.engine = engine
    app.state.session_factory = make_session_factory(engine)
    yield
    await engine.dispose()


def create_app() -> FastAPI:
    app = FastAPI(title="agent-runtime", lifespan=lifespan)
    app.include_router(health.router)
    app.include_router(runs.router)
    app.include_router(steps.router)
    app.include_router(events.router)
    return app


app = create_app()
