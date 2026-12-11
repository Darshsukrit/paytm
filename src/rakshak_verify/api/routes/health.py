"""Health check route."""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(prefix="/health")


@router.get("")
async def health() -> dict[str, str]:
    """Liveness/readiness probe."""
    return {"status": "ok"}
