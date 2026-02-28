"""OpenAPI snapshot test: breaking endpoint changes require intentional update."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.main import create_app

SNAPSHOT = Path(__file__).parent.parent / "snapshots" / "openapi.json"


@pytest.fixture(scope="module")
def client():
    # Don't use context manager: avoids lifespan (which requires DBOS system DB).
    # /openapi.json and /healthz are served from app schema without lifespan.
    return TestClient(create_app())


def test_openapi_snapshot(client: TestClient) -> None:
    actual = client.get("/openapi.json").json()
    expected = json.loads(SNAPSHOT.read_text())
    assert actual == expected, (
        "OpenAPI schema changed. If intentional: "
        'uv run python -c "import json; from fastapi.testclient import TestClient; '
        "from api.main import create_app; app=create_app(); "
        "[open('tests/snapshots/openapi.json','w').write(json.dumps(c.get('/openapi.json').json(),indent=2)) "
        'for c in [TestClient(app).__enter__()]]"'
    )


def test_healthz(client: TestClient) -> None:
    assert client.get("/healthz").json() == {"ok": True}
