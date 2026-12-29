from contextlib import asynccontextmanager
from threading import Event, Thread

from fastapi import FastAPI

from app.application.services.outbox_worker import OutboxWorker
from app.infrastructure.messaging.rabbitmq_event_publisher import (
    RabbitMQEventPublisher,
)
from app.infrastructure.persistence.database import SessionLocal
from app.presentation.api.doctor_routes import router as doctor_router
from app.presentation.api.error_handlers import register_error_handlers
from app.presentation.api.internal_doctor_routes import (
    router as internal_doctor_router,
)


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


app.include_router(doctor_router)
register_error_handlers(app)

app.include_router(internal_doctor_router)


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    """Check whether the service is running."""
    return {"status": "healthy"}
