
from decimal import Decimal
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.domain.entities.doctor import Doctor
from app.domain.value_objects.money import Money
from app.presentation.api.doctor_routes import (
    get_availability_service,
    get_doctor_service,
)
from app.presentation.api.error_handlers import register_error_handlers
from app.presentation.api.internal_doctor_routes import router

VALID_HEADERS = {"X-Correlation-ID": str(uuid4())}

class FakeDoctorService:
    def __init__(self):
        self.doctor = None

    def get_doctor(self, doctor_id):
        if self.doctor is None or self.doctor.id != doctor_id:
            raise LookupError("doctor not found")
        return self.doctor


class FakeAvailabilityService:
    def __init__(self):
        self.available = True
        self.error = None
        self.call = None

    def is_available(self, doctor_id, start_at, end_at):
        self.call = (doctor_id, start_at, end_at)

        if self.error is not None:
            raise self.error

        return self.available


def create_doctor():
    return Doctor(
        id=uuid4(),
        user_id=uuid4(),
        facility_id=uuid4(),
        name="Dr. Jane Smith",
        specialty="Cardiology",
        consultation_price=Money(Decimal("75.00")),
        average_rating=4.8,
        rating_count=25,
    )


def create_test_client():
    app = FastAPI()
    app.include_router(router)
    register_error_handlers(app)

    doctor_service = FakeDoctorService()
    availability_service = FakeAvailabilityService()

    app.dependency_overrides[get_doctor_service] = lambda: doctor_service
    app.dependency_overrides[get_availability_service] = (
        lambda: availability_service
    )

    return TestClient(app), doctor_service, availability_service


def test_check_doctor_slot_returns_available_and_consultation_price():
    client, doctor_service, availability_service = create_test_client()
    doctor = create_doctor()
    doctor_service.doctor = doctor

    response = client.get(
        f"/internal/v1/doctors/{doctor.id}/slots/check",
        params={
            "start_at": "2026-12-30T09:00:00+02:00",
            "end_at": "2026-12-30T09:30:00+02:00",
        },
        headers=VALID_HEADERS,
    )

    assert response.status_code == 200
    assert response.json() == {
        "doctor_id": str(doctor.id),
        "available": True,
        "consultation_price": {
            "amount": "75.00",
            "currency": "EUR",
        },
    }

    assert availability_service.call is not None
    assert availability_service.call[0] == doctor.id


def test_check_doctor_slot_returns_unavailable():
    client, doctor_service, availability_service = create_test_client()
    doctor = create_doctor()
    doctor_service.doctor = doctor
    availability_service.available = False

    response = client.get(
        f"/internal/v1/doctors/{doctor.id}/slots/check",
        params={
            "start_at": "2026-12-30T09:00:00+02:00",
            "end_at": "2026-12-30T09:30:00+02:00",
        },
        headers=VALID_HEADERS,
    )

    assert response.status_code == 200
    assert response.json()["available"] is False


def test_check_doctor_slot_returns_404_for_unknown_doctor():
    client, _, _ = create_test_client()
    unknown_doctor_id = uuid4()

    response = client.get(
        f"/internal/v1/doctors/{unknown_doctor_id}/slots/check",
        params={
            "start_at": "2026-12-30T09:00:00+02:00",
            "end_at": "2026-12-30T09:30:00+02:00",
        },
        headers=VALID_HEADERS,
    )

    assert response.status_code == 404
    assert response.json()["code"] == "DOCTOR_NOT_FOUND"


def test_check_doctor_slot_rejects_missing_timezone():
    client, doctor_service, _ = create_test_client()
    doctor = create_doctor()
    doctor_service.doctor = doctor

    response = client.get(
        f"/internal/v1/doctors/{doctor.id}/slots/check",
        params={
            "start_at": "2026-12-30T09:00:00",
            "end_at": "2026-12-30T09:30:00",
        },
        headers=VALID_HEADERS,
    )

    assert response.status_code == 400
    assert response.json()["code"] == "TIMEZONE_REQUIRED"


def test_check_doctor_slot_rejects_invalid_interval():
    client, doctor_service, _ = create_test_client()
    doctor = create_doctor()
    doctor_service.doctor = doctor

    response = client.get(
        f"/internal/v1/doctors/{doctor.id}/slots/check",
        params={
            "start_at": "2026-12-30T09:30:00+02:00",
            "end_at": "2026-12-30T09:00:00+02:00",
        },
        headers=VALID_HEADERS,
    )

    assert response.status_code == 400
    assert response.json()["code"] == "INVALID_TIME_INTERVAL"


def test_check_doctor_slot_returns_503_when_verification_fails():
    client, doctor_service, availability_service = create_test_client()
    doctor = create_doctor()
    doctor_service.doctor = doctor
    availability_service.error = SQLAlchemyError("Database unavailable")

    response = client.get(
        f"/internal/v1/doctors/{doctor.id}/slots/check",
        params={
            "start_at": "2026-12-30T09:00:00+02:00",
            "end_at": "2026-12-30T09:30:00+02:00",
        },
        headers=VALID_HEADERS,
    )

    assert response.status_code == 503
    assert response.json()["code"] == (
        "AVAILABILITY_VERIFICATION_UNAVAILABLE"
    )

def test_check_doctor_slot_rejects_missing_correlation_id():
    client, _, _ = create_test_client()
    doctor_id = uuid4()

    response = client.get(
        f"/internal/v1/doctors/{doctor_id}/slots/check",
        params={
            "start_at": "2026-12-30T09:00:00+02:00",
            "end_at": "2026-12-30T09:30:00+02:00",
        },
    )

    assert response.status_code == 400
    assert response.json()["code"] == "CORRELATION_ID_REQUIRED"


def test_check_doctor_slot_rejects_invalid_correlation_id():
    client, _, _ = create_test_client()
    doctor_id = uuid4()

    response = client.get(
        f"/internal/v1/doctors/{doctor_id}/slots/check",
        params={
            "start_at": "2026-12-30T09:00:00+02:00",
            "end_at": "2026-12-30T09:30:00+02:00",
        },
        headers={"X-Correlation-ID": "not-a-uuid"},
    )

    assert response.status_code == 400
    assert response.json()["code"] == "INVALID_CORRELATION_ID"