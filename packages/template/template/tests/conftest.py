"""conftest.py — shared fixtures for generated project tests."""

from __future__ import annotations

from importlib import import_module

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def test_client() -> TestClient:
    app = import_module("api.main").app
    return TestClient(app)
