"""Liveness and readiness. Readiness checks PostgreSQL only: tokens validate from cached keys."""

from __future__ import annotations

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from src.interfaces.api.dependencies import Container, get_container

router = APIRouter(tags=["health"])

_READINESS_TIMEOUT_SECONDS = 2.0


@router.get("/health", summary="Liveness (alias of /health/live)")
@router.get("/health/live", summary="Liveness: the process is running")
async def live() -> dict[str, str]:
    return {"status": "healthy"}


@router.get("/health/ready", summary="Readiness: the service can serve requests")
async def ready(container: Annotated[Container, Depends(get_container)]) -> JSONResponse:
    try:
        await asyncio.wait_for(container.check_database(), timeout=_READINESS_TIMEOUT_SECONDS)
    except Exception:
        return JSONResponse(
            {"status": "unavailable", "checks": {"database": "down"}}, status_code=503
        )
    return JSONResponse({"status": "ready", "checks": {"database": "up"}})
