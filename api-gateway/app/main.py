"""Application factory and ASGI entry point (uvicorn app.main:app)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.auth import JwksCache, TokenValidator
from app.config import Settings, get_settings
from app.correlation import HEADER_NAME, CorrelationIdMiddleware
from app.gateway import router as gateway_router
from app.health import router as health_router
from app.logging_setup import setup_logging
from app.metrics import router as metrics_router
from app.problems import register_exception_handlers
from app.proxy import UpstreamClient
from app.ratelimit import RateLimiter
from app.websocket import router as websocket_router


def create_app(
    settings: Settings | None = None, transport: httpx.AsyncBaseTransport | None = None
) -> FastAPI:
    """``transport`` replaces the network for the outgoing HTTP calls (used by the tests)."""
    settings = settings or get_settings()
    setup_logging(settings.log_level)

    upstream = UpstreamClient(settings, transport=transport)
    jwks_client = httpx.AsyncClient(
        timeout=httpx.Timeout(settings.upstream_timeout_seconds), transport=transport
    )
    jwks = JwksCache(jwks_client, settings.keycloak_jwks_url, settings.jwks_cache_seconds)
    validator = TokenValidator(
        jwks,
        issuer=settings.keycloak_issuer,
        audience=settings.jwt_audience,
        leeway_seconds=settings.jwt_leeway_seconds,
    )
    rate_limiter = (
        RateLimiter(settings.rate_limit_requests, settings.rate_limit_window_seconds)
        if settings.rate_limit_enabled
        else None
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await upstream.aclose()
        await jwks_client.aclose()

    app = FastAPI(
        title="CliniLink API Gateway",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.upstream = upstream
    app.state.jwks = jwks
    app.state.validator = validator
    app.state.rate_limiter = rate_limiter

    register_exception_handlers(app)
    app.include_router(health_router)
    app.include_router(metrics_router)
    # The WebSocket route first: it shares the /api/v1/ws prefix with the HTTP catch-all.
    app.include_router(websocket_router)
    app.include_router(gateway_router)

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "Idempotency-Key", HEADER_NAME],
            expose_headers=[HEADER_NAME, "Retry-After", "Location"],
        )
    # Added last, so it runs first: every response, CORS and errors included, gets the id.
    app.add_middleware(CorrelationIdMiddleware)
    return app


app = create_app()
