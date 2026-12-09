from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from app.application.exceptions.doctor_profile_service_unavailable_error import (
    DoctorProfileServiceUnavailableError,
)
from app.application.use_cases.get_doctor_daily_appointments import (
    GetDoctorDailyAppointmentsUseCase,
)
from app.domain.entities.appointment import Appointment
from app.domain.enums.appointment_status import AppointmentStatus
from app.domain.value_objects.money import Money
from app.main import app
from app.presentation.dependencies.authentication import get_current_user
from app.presentation.dependencies.doctor_profile_service import (
    get_doctor_profile_service,
)
from app.presentation.dependencies.use_cases import (
    get_doctor_daily_appointments_use_case,
)
from app.presentation.security.authenticated_user import AuthenticatedUser


TEST_DOCTOR_ID = UUID("22222222-2222-4222-8222-222222222222")
TEST_PATIENT_ID = UUID("11111111-1111-4111-8111-111111111111")


class FakeAppointmentRepository:
    def __init__(self, appointments=None):
        self.appointments = appointments or []
        self.requested_doctor_id = None
        self.requested_date = None
        self.requested_timezone = None

    def find_by_doctor_and_date(
        self,
        doctor_id,
        appointment_date,
        timezone_name,
    ):
        self.requested_doctor_id = doctor_id
        self.requested_date = appointment_date
        self.requested_timezone = timezone_name
        return self.appointments


class FakeDoctorProfileService:
    def __init__(self, timezone_name="Europe/Paris", error=None):
        self.timezone_name = timezone_name
        self.error = error
        self.requested_doctor_id = None

    def get_timezone(self, doctor_id):
        self.requested_doctor_id = doctor_id

        if self.error is not None:
            raise self.error

        return self.timezone_name


def create_appointment():
    return Appointment.reconstitute(
        id=UUID("33333333-3333-4333-8333-333333333333"),
        patient_id=TEST_PATIENT_ID,
        doctor_id=TEST_DOCTOR_ID,
        facility_id=UUID("44444444-4444-4444-8444-444444444444"),
        start_at=datetime(
            2027, 3, 15, 10, 0, tzinfo=timezone.utc
        ),
        end_at=datetime(
            2027, 3, 15, 10, 30, tzinfo=timezone.utc
        ),
        price=Money(Decimal("50.00"), "EUR"),
        status=AppointmentStatus.RESERVED,
        version=1,
    )


@pytest.fixture
def doctor_api_context():
    repository = FakeAppointmentRepository(
        appointments=[create_appointment()]
    )
    use_case = GetDoctorDailyAppointmentsUseCase(repository)
    profile_service = FakeDoctorProfileService()

    authenticated_user = AuthenticatedUser(
        subject="doctor-test-subject",
        claims={
            "sub": "doctor-test-subject",
            "doctor_id": str(TEST_DOCTOR_ID),
        },
    )

    original_overrides = app.dependency_overrides.copy()

    app.dependency_overrides[get_doctor_daily_appointments_use_case] = (
        lambda: use_case
    )
    app.dependency_overrides[get_doctor_profile_service] = (
        lambda: profile_service
    )
    app.dependency_overrides[get_current_user] = (
        lambda: authenticated_user
    )

    try:
        with TestClient(app) as client:
            yield client, repository, profile_service

    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original_overrides)


def test_get_doctor_daily_appointments_returns_appointments(
    doctor_api_context,
):
    client, repository, profile_service = doctor_api_context

    response = client.get(
        "/api/v1/doctors/me/appointments",
        params={"date": "2027-03-15"},
    )

    assert response.status_code == 200

    body = response.json()

    assert len(body) == 1
    assert body[0]["doctor_id"] == str(TEST_DOCTOR_ID)
    assert body[0]["status"] == "RESERVED"
    assert body[0]["price"] == {
        "amount": "50.00",
        "currency": "EUR",
    }

    assert profile_service.requested_doctor_id == TEST_DOCTOR_ID
    assert repository.requested_doctor_id == TEST_DOCTOR_ID
    assert repository.requested_date.isoformat() == "2027-03-15"
    assert repository.requested_timezone == "Europe/Paris"


def test_get_doctor_daily_appointments_returns_empty_list(
    doctor_api_context,
):
    client, repository, profile_service = doctor_api_context
    repository.appointments = []

    response = client.get(
        "/api/v1/doctors/me/appointments",
        params={"date": "2027-03-15"},
    )

    assert response.status_code == 200
    assert response.json() == []


def test_get_doctor_daily_appointments_requires_date(
    doctor_api_context,
):
    client, repository, profile_service = doctor_api_context

    response = client.get("/api/v1/doctors/me/appointments")

    assert response.status_code == 422


def test_get_doctor_daily_appointments_rejects_invalid_date(
    doctor_api_context,
):
    client, repository, profile_service = doctor_api_context

    response = client.get(
        "/api/v1/doctors/me/appointments",
        params={"date": "not-a-date"},
    )

    assert response.status_code == 422


def test_get_doctor_daily_appointments_requires_doctor_profile(
    doctor_api_context,
):
    client, repository, profile_service = doctor_api_context

    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        subject="patient-test-subject",
        claims={
            "sub": "patient-test-subject",
            "patient_id": str(TEST_PATIENT_ID),
        },
    )

    response = client.get(
        "/api/v1/doctors/me/appointments",
        params={"date": "2027-03-15"},
    )

    assert response.status_code == 403


def test_get_doctor_daily_appointments_handles_ms2_unavailability(
    doctor_api_context,
):
    client, repository, profile_service = doctor_api_context
    profile_service.error = DoctorProfileServiceUnavailableError(
        "MS2 unavailable"
    )

    response = client.get(
        "/api/v1/doctors/me/appointments",
        params={"date": "2027-03-15"},
    )

    assert response.status_code == 503
    assert response.json()["detail"] == (
        "Doctor profile service is currently unavailable."
    )

    # The appointment use case must not run without the doctor's timezone.
    assert repository.requested_doctor_id is None