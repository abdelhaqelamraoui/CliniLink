from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.application.exceptions.idempotency_exceptions import (
    IdempotencyKeyReusedError,
)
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
    """Create an RFC 7807 Problem Details exception handler."""

    async def handler(
        request: Request,
        exc: Exception,
    ) -> JSONResponse:
        problem = {
            "type": "about:blank",
            "title": HTTPStatus(status_code).phrase,
            "status": status_code,
            "detail": detail,
            "instance": request.url.path,
        }

        return JSONResponse(
            status_code=status_code,
            content=problem,
            media_type="application/problem+json",
        )

    return handler


async def idempotency_key_reused_handler(
    request: Request,
    exc: IdempotencyKeyReusedError,
) -> JSONResponse:
    """Return a Problem Details response for an idempotency key conflict."""

    return JSONResponse(
        status_code=422,
        content={
            "type": "about:blank",
            "title": "Unprocessable Content",
            "status": 422,
            "detail": "IDEMPOTENCY_KEY_REUSED",
            "code": "IDEMPOTENCY_KEY_REUSED",
            "instance": request.url.path,
        },
        media_type="application/problem+json",
    )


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

    app.add_exception_handler(
        IdempotencyKeyReusedError,
        idempotency_key_reused_handler,
    )
