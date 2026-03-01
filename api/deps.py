"""Composition root: dependency providers for sessions, stores, and model gateway."""

from __future__ import annotations

from collections.abc import AsyncIterator
from functools import lru_cache

from fastapi import Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from infra.model.pydantic_ai_gateway import (
    ModelGatewayConfigError,
    PydanticAIModelGateway,
    ensure_model_gateway_config,
)
from infra.repos.artifact_repo import ArtifactRepo
from infra.repos.event_repo import EventRepo
from infra.repos.io_freeze_repo import IoFreezeRepo
from infra.repos.run_repo import RunRepo
from infra.repos.step_repo import StepRepo
from infra.settings import get_settings
from runtime.ports.durable import DurableRunner


def ensure_live_model_ready() -> None:
    """Fail fast when a live provider-backed model cannot be constructed."""
    settings = get_settings()
    try:
        ensure_model_gateway_config(
            model_id=settings.model_id,
            openai_api_key=settings.openai_api_key,
            deepseek_api_key=settings.deepseek_api_key,
        )
    except ModelGatewayConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@lru_cache
def get_model_gateway() -> PydanticAIModelGateway:
    """Singleton model gateway; constructed once from settings."""
    ensure_live_model_ready()
    settings = get_settings()
    return PydanticAIModelGateway(model_id=settings.model_id)


@lru_cache
def get_durable_runner() -> DurableRunner:
    """Singleton durable runner; constructed once from settings."""
    from infra.dbos.runtime import InfraDurableRunner

    settings = get_settings()
    return InfraDurableRunner(model_id=settings.model_id)


def resolve_durable_runner(request: Request) -> DurableRunner:
    """Resolve get_durable_runner while honoring FastAPI dependency overrides."""
    override = request.app.dependency_overrides.get(get_durable_runner)
    if override is not None:
        return override()
    return get_durable_runner()


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Yield a DB session from the app-lifespan session factory; auto-commit on success."""
    async with request.app.state.session_factory() as session, session.begin():
        yield session


def get_run_store(session: AsyncSession = Depends(get_session)) -> RunRepo:
    return RunRepo(session)


def get_step_store(session: AsyncSession = Depends(get_session)) -> StepRepo:
    return StepRepo(session)


def get_event_store(session: AsyncSession = Depends(get_session)) -> EventRepo:
    return EventRepo(session)


def get_artifact_store(session: AsyncSession = Depends(get_session)) -> ArtifactRepo:
    return ArtifactRepo(session)


def get_io_freeze_store(session: AsyncSession = Depends(get_session)) -> IoFreezeRepo:
    return IoFreezeRepo(session)
