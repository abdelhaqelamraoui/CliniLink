import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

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
    AppointmentCancellationError,
    AppointmentDomainError,
    AppointmentReschedulingError,
    InvalidAppointmentPriceError,
    InvalidAppointmentTimeError,
    InvalidAppointmentTransitionError,
)
from app.presentation.api.exception_handlers import (
    register_exception_handlers,
)


@pytest.fixture
def client():
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/test/{exception_name}")
    def raise_exception(exception_name: str):
        exceptions = {
            "not-found": AppointmentNotFoundError,
            "slot-conflict": AppointmentSlotConflictError,
            "availability-unavailable": (
                AvailabilityServiceUnavailableError
            ),
            "unavailable": DoctorUnavailableError,
            "invalid-time": InvalidAppointmentTimeError,
            "invalid-price": InvalidAppointmentPriceError,
            "transition": InvalidAppointmentTransitionError,
            "cancellation": AppointmentCancellationError,
            "rescheduling": AppointmentReschedulingError,
        }

        exception_class = exceptions[exception_name]
        raise exception_class("Test exception")

    return TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize(
    ("exception_name", "expected_status", "expected_title", "expected_detail"),
    [
        ("not-found", 404, "Not Found", "Appointment not found."),
        (
            "slot-conflict",
            409,
            "Conflict",
            "The doctor already has an appointment during this period.",
        ),
        (
            "availability-unavailable",
            503,
            "Service Unavailable",
            "Doctor availability could not be verified. Please try again.",
        ),
        ("unavailable", 409, "Conflict", "The doctor is unavailable."),
        (
            "invalid-time",
            422,
            "Unprocessable Content",
            "The appointment time is invalid.",
        ),
        (
            "invalid-price",
            500,
            "Internal Server Error",
            "An internal appointment error occurred.",
        ),
        (
            "transition",
            409,
            "Conflict",
            "The requested appointment operation cannot be completed.",
        ),
        (
            "cancellation",
            409,
            "Conflict",
            "The requested appointment operation cannot be completed.",
        ),
        (
            "rescheduling",
            409,
            "Conflict",
            "The requested appointment operation cannot be completed.",
        ),
    ],
)
def test_application_exceptions_return_problem_details(
    client,
    exception_name,
    expected_status,
    expected_title,
    expected_detail,
):
    response = client.get(f"/test/{exception_name}")

    assert response.status_code == expected_status
    assert response.headers["content-type"].startswith(
        "application/problem+json"
    )

    assert response.json() == {
        "type": "about:blank",
        "title": expected_title,
        "status": expected_status,
        "detail": expected_detail,
        "instance": f"/test/{exception_name}",
    }