"""Application factory."""

from __future__ import annotations

import asyncio
import contextlib
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from src.infrastructure.settings import load_settings
from src.interfaces.api.bootstrap import build_container
from src.interfaces.api.dependencies import Container
from src.interfaces.api.middleware import CorrelationIdMiddleware
from src.interfaces.api.problems import register_exception_handlers
from src.interfaces.api.routers import (
    admin_staff,
    admin_users,
    auth,
    health,
    internal,
    metrics,
    users,
)
from src.interfaces.api.routers.metrics import HttpMetricsMiddleware
from src.interfaces.api.startup import reconcile_on_startup

_DESCRIPTION = (
    "MS1 of CliniLink: user profiles, roles and staff assignments. "
    "Authentication is done by Keycloak; send its access token as `Authorization: Bearer <token>`."
)


def create_app(container: Container | None = None) -> FastAPI:
    """Production: ``create_app()`` builds everything from environment variables at startup.

    Tests: pass a ready-made Container (fakes, test database).
    """
    docs_enabled = container is not None or os.environ.get("APP_ENV", "dev") == "dev"

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if container is not None:
            yield
            return
        built = build_container(load_settings())
        app.state.container = built
        # In the background: the API answers at once, even while Keycloak is still starting.
        reconciliation = asyncio.create_task(reconcile_on_startup(built))
        try:
            yield
        finally:
            reconciliation.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await reconciliation
            await built.close()

    app = FastAPI(
        title="CliniLink User Authentication Service",
        version="0.1.0",
        description=_DESCRIPTION,
        lifespan=lifespan,
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
        swagger_ui_parameters={"persistAuthorization": True},
    )
    if container is not None:
        app.state.container = container

    # Starlette wraps middleware in reverse order; adding CorrelationIdMiddleware last
    # keeps it outermost so correlation_id_var and X-Correlation-ID are active first.
    app.add_middleware(HttpMetricsMiddleware)
    app.add_middleware(CorrelationIdMiddleware)
    register_exception_handlers(app)
    app.include_router(health.router)
    app.include_router(metrics.router)
    app.include_router(auth.router)
    app.include_router(users.router)
    app.include_router(admin_users.router)
    app.include_router(admin_staff.router)
    app.include_router(internal.router)
    return app
