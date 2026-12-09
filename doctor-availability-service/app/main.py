from contextlib import asynccontextmanager
from threading import Event, Thread

from fastapi import FastAPI

from app.application.services.outbox_worker import OutboxWorker
from app.infrastructure.messaging.rabbitmq_event_publisher import (
    RabbitMQEventPublisher,
)
from app.infrastructure.persistence.database import SessionLocal


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Start and stop the background outbox publisher."""
    stop_event = Event()

    worker = OutboxWorker(
        session_factory=SessionLocal,
        publisher=RabbitMQEventPublisher(),
    )

    worker_thread = Thread(
        target=worker.run_forever,
        args=(stop_event,),
        name="outbox-worker",
        daemon=True,
    )

    app.state.outbox_worker = worker
    worker_thread.start()

    try:
        yield
    finally:
        stop_event.set()
        worker_thread.join(timeout=10)


app = FastAPI(
    title="CliniLink Doctor & Availability Service",
    description=(
        "API for doctor profiles, consultation prices, working schedules and absences."
    ),
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    """Check whether the service is running."""
    return {"status": "healthy"}
