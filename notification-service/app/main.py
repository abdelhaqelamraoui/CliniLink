import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import router
from app.config import get_settings
from app.consumer import EventConsumer
from app.contacts import UserAuthContacts
from app.db import SessionLocal, init_db
from app.dispatcher import run_dispatcher
from app.models import Channel
from app.senders import EmailSender, InAppSender
from app.service import NotificationService

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    await init_db()

    contacts = UserAuthContacts(settings)
    senders = {Channel.EMAIL: EmailSender(settings, contacts), Channel.IN_APP: InAppSender()}
    service = NotificationService(SessionLocal, settings, senders, contacts)
    consumer = EventConsumer(service, settings)
    stop = asyncio.Event()
    tasks = [
        asyncio.create_task(consumer.run()),
        asyncio.create_task(run_dispatcher(service, settings.dispatch_interval_seconds, stop)),
    ]

    yield

    stop.set()
    for t in tasks:
        t.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    await consumer.close()
    await contacts.close()


app = FastAPI(title="CliniLink Notification Service", version="1.0.0", lifespan=lifespan)
app.include_router(router)


@app.get("/health", tags=["health"])
async def health() -> dict:
    return {"status": "UP"}
