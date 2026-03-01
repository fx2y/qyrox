"""conftest.py — shared fixtures for generated project tests."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api.main import app


@pytest.fixture
def test_client() -> TestClient:
    return TestClient(app)
