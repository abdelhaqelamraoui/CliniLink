import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.config import get_settings
from app.observability import install as install_observability
from app.observability import setup_logging
from app.domain.errors import DomainError
from app.infrastructure.messaging.consumer import EventConsumer
from app.infrastructure.messaging.relay import run_relay
from app.infrastructure.persistence.database import SessionLocal, engine
from app.infrastructure.seed import seed_dev_data
from app.presentation.api.routes import api, internal

setup_logging()
log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    if settings.seed_dev_data:
        await asyncio.to_thread(seed_dev_data, SessionLocal)
    consumer = EventConsumer(settings)
    app.state.consumer = consumer
    tasks = []
    if settings.messaging_enabled:
        tasks = [
            asyncio.create_task(consumer.run()),
            asyncio.create_task(run_relay(settings)),
        ]
    yield
    for t in tasks:
        t.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    await consumer.close()


def problem(status: int, code: str, title: str, detail: str, **extra) -> JSONResponse:
    return JSONResponse(
        {
            "type": "about:blank",
            "title": title,
            "status": status,
            "code": code,
            "detail": detail,
            **extra,
        },
        status_code=status,
        media_type="application/problem+json",
    )


def create_app() -> FastAPI:
    app = FastAPI(
        title="CliniLink Doctor & Availability Service",
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/api/v1/doctors/docs",
        openapi_url="/api/v1/doctors/openapi.json",
    )
    install_observability(app, "doctor-availability-service", app.version)
    app.include_router(api)
    app.include_router(internal)

    @app.exception_handler(DomainError)
    async def domain_error(_: Request, e: DomainError):
        title = e.code.replace("_", " ").capitalize()
        return problem(e.status, e.code, title, e.detail, **e.extra)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, e: RequestValidationError):
        details = [{"loc": list(err["loc"]), "msg": err["msg"]} for err in e.errors()]
        return problem(
            422,
            "VALIDATION_FAILED",
            "Validation failed",
            "the request is invalid",
            errors=details,
        )

    @app.get("/health/live", tags=["health"])
    def live() -> dict:
        return {"status": "UP"}

    @app.get("/health/ready", tags=["health"])
    def ready() -> JSONResponse:
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception:
            return JSONResponse({"status": "DOWN", "database": "DOWN"}, status_code=503)
        consumer = getattr(app.state, "consumer", None)
        broker = "UP" if consumer and consumer.connected else "DOWN"
        return JSONResponse({"status": "UP", "database": "UP", "broker": broker})

    return app


app = create_app()
