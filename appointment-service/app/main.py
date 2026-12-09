from fastapi import FastAPI

from app.presentation.api.exception_handlers import (
    register_exception_handlers,
)
from app.presentation.api.routes import router as appointment_router
from app.presentation.middleware.correlation_id import (
    CorrelationIdMiddleware,
)


app = FastAPI(
    title="CliniLink Appointment Service",
    description="Manages patient appointments",
    version="1.0.0",
)

app.add_middleware(CorrelationIdMiddleware)

register_exception_handlers(app)

app.include_router(appointment_router)


@app.get("/")
def root():
    return {
        "message": "CliniLink Appointment Service is running"
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}