import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import admin, router
from app.config import get_settings
from app.consumer import EventConsumer
from app.db import SessionLocal, init_db
from app.dispatcher import run_dispatcher
from app.senders import build_senders
from app.service import NotificationService

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    await init_db()

    service = NotificationService(SessionLocal, settings, build_senders(settings))
    app.state.service = service
    stop = asyncio.Event()
    tasks = []

    consumer = EventConsumer(service, settings)
    if settings.consumer_enabled:
        tasks.append(asyncio.create_task(consumer.run()))
    if settings.scheduler_enabled:
        tasks.append(asyncio.create_task(run_dispatcher(service, settings.dispatch_interval_seconds, stop)))

    yield

    stop.set()
    for t in tasks:
        t.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    await consumer.close()


app = FastAPI(title="CliniLink Notification Service", version="1.0.0", lifespan=lifespan)
app.include_router(router)
app.include_router(admin)


@app.get("/health", tags=["health"])
async def health() -> dict:
    return {"status": "UP", "service": get_settings().service_name}
