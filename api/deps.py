"""Composition root: Settings, dependency providers for session and store ports."""

from __future__ import annotations

from collections.abc import AsyncIterator
from functools import lru_cache

from fastapi import Depends, Request
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.ext.asyncio import AsyncSession

from infra.model.pydantic_ai_gateway import PydanticAIModelGateway
from infra.repos.blob_repo import BlobRepo
from infra.repos.event_repo import EventRepo
from infra.repos.run_repo import RunRepo
from infra.repos.step_repo import StepRepo
from infra.repos.tool_repo import ToolCallRepo


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost/agent"
    model_id: str = "openai:gpt-4.1-mini"


@lru_cache
def get_settings() -> Settings:
    return Settings()


@lru_cache
def get_model_gateway() -> PydanticAIModelGateway:
    """Singleton model gateway; constructed once from settings."""
    return PydanticAIModelGateway(model_id=get_settings().model_id)


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Yield a DB session from the app-lifespan session factory; auto-commit on success."""
    async with request.app.state.session_factory() as session, session.begin():
        yield session


def get_run_store(session: AsyncSession = Depends(get_session)) -> RunRepo:
    return RunRepo(session)


def get_step_store(session: AsyncSession = Depends(get_session)) -> StepRepo:
    return StepRepo(session)


def get_tool_store(session: AsyncSession = Depends(get_session)) -> ToolCallRepo:
    return ToolCallRepo(session)


def get_blob_store(session: AsyncSession = Depends(get_session)) -> BlobRepo:
    return BlobRepo(session)


def get_event_store(session: AsyncSession = Depends(get_session)) -> EventRepo:
    return EventRepo(session)
