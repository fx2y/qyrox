"""Unit tests: dependency providers fail with operator-grade config errors."""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from api import deps
from infra.settings import Settings


def test_get_model_gateway_requires_provider_key(monkeypatch) -> None:
    deps.get_model_gateway.cache_clear()

    monkeypatch.setattr(
        deps,
        "get_settings",
        lambda: Settings(model_id="openai:gpt-4.1-mini", openai_api_key=None),
    )

    with pytest.raises(HTTPException) as exc:
        deps.get_model_gateway()

    assert exc.value.status_code == 503
    assert "OPENAI_API_KEY" in str(exc.value.detail)
    deps.get_model_gateway.cache_clear()


def test_get_model_gateway_requires_deepseek_key(monkeypatch) -> None:
    deps.get_model_gateway.cache_clear()

    monkeypatch.setattr(
        deps,
        "get_settings",
        lambda: Settings(model_id="deepseek:deepseek-chat", deepseek_api_key=None),
    )

    with pytest.raises(HTTPException) as exc:
        deps.get_model_gateway()

    assert exc.value.status_code == 503
    assert "DEEPSEEK_API_KEY" in str(exc.value.detail)
    deps.get_model_gateway.cache_clear()
