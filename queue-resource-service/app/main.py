import asyncio
import contextlib
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.openapi.utils import get_openapi

from app import __version__, api, health, metrics, resources, ws
from app.config import settings
from app.consumer import consumer
from app.db import SessionLocal, engine
from app.errors import install_error_handlers
from app.logging_setup import correlation_id_var, setup_logging
from app.realtime import broadcaster

setup_logging(settings.log_level)


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.seed_dev_data:
        await resources.seed_dev_resources(SessionLocal)
    await broadcaster.start()
    consumer_task = asyncio.create_task(consumer.run()) if settings.consumer_enabled else None
    yield
    if consumer_task:
        consumer_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await consumer_task
    await broadcaster.stop()
    await engine.dispose()


app = FastAPI(
    title="CliniLink Queue & Resource Management Service",
    version=__version__,
    lifespan=lifespan,
    docs_url="/api/v1/queues/docs",
    openapi_url="/api/v1/queues/openapi.json",
)


@app.middleware("http")
async def correlation_id(request: Request, call_next):
    cid = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())
    request.state.correlation_id = cid
    token = correlation_id_var.set(cid)
    try:
        response = await call_next(request)
    finally:
        correlation_id_var.reset(token)
    response.headers["X-Correlation-ID"] = cid
    return response


app.middleware("http")(metrics.track_http)
install_error_handlers(app)
app.include_router(health.router)
app.include_router(metrics.router)
app.include_router(api.router)
app.include_router(resources.router)
app.include_router(ws.router)


def _openapi() -> dict:
    """Validation errors are answered with 400 Problem Details (app/errors.py), not FastAPI's 422."""
    if app.openapi_schema is None:
        schema = get_openapi(title=app.title, version=app.version, routes=app.routes,
                             description="Live doctor and resource queues (FR9, FR19-FR21, NFR9). "
                                         "WebSocket: /api/v1/ws/queues/doctors/{doctor_id} and "
                                         "/api/v1/ws/queues/resources/{resource_id} (public, anonymized).")
        for path in schema["paths"].values():
            for op in path.values():
                responses = op.get("responses", {})
                responses.pop("422", None)
                for status, resp in responses.items():
                    if status.startswith(("4", "5")) and "application/json" in resp.get("content", {}):
                        resp["content"] = {"application/problem+json": resp["content"]["application/json"]}
        for name in ("HTTPValidationError", "ValidationError"):
            schema.get("components", {}).get("schemas", {}).pop(name, None)
        app.openapi_schema = schema
    return app.openapi_schema


app.openapi = _openapi
