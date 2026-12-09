import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app import errors
from app.api import router
from app.config import get_settings
from app.observability import install as install_observability
from app.observability import setup_logging
from app.db import engine
from app.relay import run_relay

setup_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    tasks = [asyncio.create_task(run_relay(settings))] if settings.messaging_enabled else []
    yield
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


app = FastAPI(
    title="CliniLink Feedback Service",
    description="Patients rate their completed visits (FR18).",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/api/v1/ratings/docs",
    openapi_url="/api/v1/ratings/openapi.json",
)
install_observability(app, "feedback-service", app.version)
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
    return JSONResponse({"status": "UP", "database": "UP"})
