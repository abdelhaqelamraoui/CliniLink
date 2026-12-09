import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.config import get_settings
from app.observability import install as install_observability
from app.observability import setup_logging
from app.infrastructure.jobs import run_jobs
from app.infrastructure.messaging.consumer import EventConsumer
from app.infrastructure.messaging.relay import run_relay
from app.infrastructure.persistence.database import engine
from app.presentation.api.exception_handlers import register_exception_handlers
from app.presentation.api.routes import router as appointment_router

setup_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    consumer = EventConsumer(settings)
    app.state.consumer = consumer
    tasks = []
    if settings.messaging_enabled:
        tasks += [
            asyncio.create_task(consumer.run()),
            asyncio.create_task(run_relay(settings)),
        ]
    if settings.jobs_enabled:
        tasks.append(asyncio.create_task(run_jobs(settings)))
    yield
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    await consumer.close()


app = FastAPI(
    title="CliniLink Appointment Service",
    description="Books, reschedules and cancels appointments (MS3).",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/api/v1/appointments/docs",
    openapi_url="/api/v1/appointments/openapi.json",
)

install_observability(app, "appointment-service", app.version)
register_exception_handlers(app)
app.include_router(appointment_router)


@app.get("/health/live", tags=["Health"])
def live() -> dict:
    return {"status": "UP"}


@app.get("/health/ready", tags=["Health"])
def ready() -> JSONResponse:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse({"status": "DOWN", "database": "DOWN"}, status_code=503)
    consumer = getattr(app.state, "consumer", None)
    broker = "UP" if consumer and consumer.connected else "DOWN"
    return JSONResponse({"status": "UP", "database": "UP", "broker": broker})
