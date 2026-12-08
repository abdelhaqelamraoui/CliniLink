"""Liveness and readiness of the gateway itself (it does not probe the downstream services)."""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/health", summary="Liveness (alias of /health/live)")
@router.get("/health/live", summary="Liveness: the process is running")
async def live() -> dict[str, str]:
    return {"status": "healthy"}


@router.get("/health/ready", summary="Readiness: the gateway can serve requests")
async def ready() -> dict[str, str]:
    return {"status": "ready"}
