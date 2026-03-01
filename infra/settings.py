"""Shared env/settings helpers for app, alembic, and bootstrap scripts."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_DOTENV_PATH = Path(".env")


def load_dotenv(*, override: bool = False) -> None:
    """Hydrate process env from .env so non-pydantic consumers see the same config."""
    if not _DOTENV_PATH.exists():
        return
    for line in _DOTENV_PATH.read_text().splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        name, value = stripped.split("=", 1)
        key = name.strip()
        parsed = value.strip().strip("'\"")
        if not key:
            continue
        if override or key not in os.environ:
            os.environ[key] = parsed


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost/agent"
    # DBOS system DB (psycopg/sync URL; DBOS does not accept asyncpg scheme)
    dbos_system_database_url: str = "postgresql://postgres:postgres@localhost/dbos_sys"
    model_id: str = "openai:gpt-4.1-mini"
    openai_api_key: str | None = None
    deepseek_api_key: str | None = None
    # Executor selection: "monty" (default, restricted sandbox) | "ptc" (full exec)
    executor_backend: str = "monty"
    # When True, MontyExecutor runs AST-based typecheck preflight before exec
    monty_typecheck: bool = False
    # Optional hard caps (0 disables dimension).
    budget_tokens: int = 0
    budget_steps: int = 0
    budget_tool_calls: int = 0
    budget_bytes: int = 0
    budget_depth: int = 0
    budget_subcalls: int = 0
    budget_watermark_ratio: float = 0.8


@lru_cache
def get_settings() -> Settings:
    load_dotenv()
    return Settings()
