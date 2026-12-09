import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import admin, router
from app.config import get_settings
from app.observability import install as install_observability
from app.observability import setup_logging
from app.consumer import EventConsumer
from app.contacts import UserAuthContacts
from app.db import SessionLocal, init_db
from app.dispatcher import run_dispatcher
from app.senders import build_senders
from app.service import NotificationService

setup_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    await init_db()

    contacts = UserAuthContacts(settings)
    service = NotificationService(SessionLocal, settings, build_senders(settings), contacts)
    app.state.service = service
    stop = asyncio.Event()
    tasks = []

    consumer = EventConsumer(service, settings)
    app.state.consumer = consumer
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
    await contacts.close()


app = FastAPI(title="CliniLink Notification Service", version="1.0.0", lifespan=lifespan)
install_observability(app, "notification-service", app.version)
app.include_router(router)
app.include_router(admin)


@app.get("/health", tags=["health"])
async def health() -> dict:
    consumer = getattr(app.state, "consumer", None)
    return {
        "status": "UP",
        "service": get_settings().service_name,
        "broker": "UP" if consumer and consumer.connected else "DOWN",
    }
