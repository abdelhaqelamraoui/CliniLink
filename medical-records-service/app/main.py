import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app import errors
from app.config import get_settings
from app.consumer import EventConsumer
from app.db import engine
from app.observability import install as install_observability
from app.observability import setup_logging
from app.presentation.api.routes.reports import router
from app.relay import run_relay

setup_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    consumer = EventConsumer(settings)
    app.state.consumer = consumer
    tasks = []
    if settings.messaging_enabled:
        tasks = [
            asyncio.create_task(consumer.run()),
            asyncio.create_task(run_relay(settings)),
        ]
    yield
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    await consumer.close()


app = FastAPI(
    title="CliniLink Medical Records Service",
    description="Medical reports written after a consultation (FR11, FR17).",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/api/v1/reports/docs",
    openapi_url="/api/v1/reports/openapi.json",
)
install_observability(app, "medical-records-service", app.version)
errors.register(app)
app.include_router(router)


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
