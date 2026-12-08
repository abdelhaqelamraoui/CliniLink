"""Liveness and readiness of the gateway itself (it does not probe the downstream services)."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.auth import JwksCache

router = APIRouter(tags=["health"])

_READINESS_TIMEOUT_SECONDS = 2.0


@router.get("/health", summary="Liveness (alias of /health/live)")
@router.get("/health/live", summary="Liveness: the process is running")
async def live() -> dict[str, str]:
    return {"status": "healthy"}


@router.get("/health/ready", summary="Readiness: the gateway can validate tokens")
async def ready(request: Request) -> JSONResponse:
    jwks: JwksCache = request.app.state.jwks
    try:
        loaded = await asyncio.wait_for(jwks.ensure_loaded(), timeout=_READINESS_TIMEOUT_SECONDS)
    except TimeoutError:
        loaded = False
    if not loaded:
        return JSONResponse({"status": "unavailable", "checks": {"jwks": "down"}}, status_code=503)
    return JSONResponse({"status": "ready", "checks": {"jwks": "up"}})
