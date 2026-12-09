from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.application.exceptions.appointment_exceptions import (
    AppointmentNotFoundError,
    AppointmentSlotConflictError,
)
from app.application.exceptions.availability_service_unavailable_error import (
    AvailabilityServiceUnavailableError,
)
from app.application.exceptions.doctor_unavailable_error import (
    DoctorUnavailableError,
)
from app.domain.exceptions.appointment_exceptions import (
    AppointmentDomainError,
    InvalidAppointmentPriceError,
    InvalidAppointmentTimeError,
)


def create_exception_handler(
    status_code: int,
    detail: str,
):
    """Create a handler that returns a safe, consistent API error."""

    async def handler(
        request: Request,
        exc: Exception,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status_code,
            content={"detail": detail},
        )

    return handler


def register_exception_handlers(app: FastAPI) -> None:
    """Register application and domain exception handlers."""

    exception_handlers = {
        AppointmentNotFoundError: (404, "Appointment not found."),
        AppointmentSlotConflictError: (
            409,
            "The doctor already has an appointment during this period.",
        ),
        AvailabilityServiceUnavailableError: (
            503,
            "Doctor availability could not be verified. Please try again.",
        ),
        DoctorUnavailableError: (409, "The doctor is unavailable."),
        InvalidAppointmentTimeError: (
            422,
            "The appointment time is invalid.",
        ),
        InvalidAppointmentPriceError: (
            500,
            "An internal appointment error occurred.",
        ),
        AppointmentDomainError: (
            409,
            "The requested appointment operation cannot be completed.",
        ),
    }

    for exception_type, (status_code, detail) in exception_handlers.items():
        app.add_exception_handler(
            exception_type,
            create_exception_handler(status_code, detail),
        )