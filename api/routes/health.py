"""Health route: GET /healthz — no DB; no deps."""

from fastapi import APIRouter

from contracts.api import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/healthz", response_model=HealthResponse)
def healthz() -> HealthResponse:
    return HealthResponse(ok=True)
