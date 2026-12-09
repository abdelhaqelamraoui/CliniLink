
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.domain.entities.appointment import Appointment
from app.domain.enums.appointment_status import AppointmentStatus
from app.domain.value_objects.money import Money
from app.main import app
from app.presentation.dependencies.appointment_repository import (
    get_appointment_repository,
)


TEST_MS2_TOKEN = "test-ms2-internal-token-" + ("a" * 40)
TEST_MS5_TOKEN = "test-ms5-internal-token-" + ("b" * 40)

MS2_HEADERS = {
    "Authorization": f"Bearer {TEST_MS2_TOKEN}",
}
MS5_HEADERS = {
    "Authorization": f"Bearer {TEST_MS5_TOKEN}",
}


class FakeAppointmentRepository:
    def __init__(self, appointments=None):
        self.appointments = appointments or []

    def get_by_id(self, appointment_id):
        for appointment in self.appointments:
            if appointment.id == appointment_id:
                return appointment

        return None

    def find_reserved_overlapping_period(
        self,
        doctor_id,
        start_at,
        end_at,
    ):
        return self.appointments


@pytest.fixture
def internal_api_context(monkeypatch):
    repository = FakeAppointmentRepository()

    monkeypatch.setenv("MS2_INTERNAL_TOKEN", TEST_MS2_TOKEN)
    monkeypatch.setenv("MS5_INTERNAL_TOKEN", TEST_MS5_TOKEN)

    original_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_appointment_repository] = (
        lambda: repository
    )

    try:
        with TestClient(app) as client:
            yield client, repository
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original_overrides)


def build_conflicts_url(doctor_id):
    return (
        f"/internal/v1/appointments/doctors/{doctor_id}/conflicts"
        "?start_at=2027-03-15T10:00:00%2B01:00"
        "&end_at=2027-03-15T11:00:00%2B01:00"
    )


def create_appointment(
    status=AppointmentStatus.RESERVED,
    doctor_id=None,
):
    start_at = datetime(2027, 3, 15, 10, 0, tzinfo=timezone.utc)

    return Appointment.reconstitute(
        id=uuid4(),
        patient_id=uuid4(),
        doctor_id=doctor_id or uuid4(),
        facility_id=uuid4(),
        start_at=start_at,
        end_at=start_at + timedelta(minutes=30),
        price=Money(Decimal("60.00"), "EUR"),
        status=status,
        version=1,
    )


def test_ms2_can_access_conflicts_endpoint(internal_api_context):
    client, repository = internal_api_context
    repository.appointments = [object()]

    response = client.get(
        build_conflicts_url(uuid4()),
        headers=MS2_HEADERS,
    )

    assert response.status_code == 200
    assert response.json() == {"has_conflicts": True}


def test_ms5_cannot_access_conflicts_endpoint(internal_api_context):
    client, _ = internal_api_context

    response = client.get(
        build_conflicts_url(uuid4()),
        headers=MS5_HEADERS,
    )

    assert response.status_code == 401


def test_conflicts_endpoint_requires_credentials(internal_api_context):
    client, _ = internal_api_context

    response = client.get(build_conflicts_url(uuid4()))

    assert response.status_code == 401


def test_conflicts_endpoint_rejects_invalid_token(internal_api_context):
    client, _ = internal_api_context

    response = client.get(
        build_conflicts_url(uuid4()),
        headers={"Authorization": "Bearer invalid-token"},
    )

    assert response.status_code == 401


def test_returns_false_when_no_reserved_appointments_overlap(
    internal_api_context,
):
    client, repository = internal_api_context

    response = client.get(
        build_conflicts_url(uuid4()),
        headers=MS2_HEADERS,
    )

    assert response.status_code == 200
    assert response.json() == {"has_conflicts": False}


def test_rejects_timezone_naive_period(internal_api_context):
    client, _ = internal_api_context
    doctor_id = uuid4()

    response = client.get(
        f"/internal/v1/appointments/doctors/{doctor_id}/conflicts",
        params={
            "start_at": "2027-03-15T10:00:00",
            "end_at": "2027-03-15T11:00:00",
        },
        headers=MS2_HEADERS,
    )

    assert response.status_code == 422


def test_rejects_invalid_period(internal_api_context):
    client, _ = internal_api_context

    response = client.get(
        f"/internal/v1/appointments/doctors/{uuid4()}/conflicts",
        params={
            "start_at": "2027-03-15T11:00:00+01:00",
            "end_at": "2027-03-15T10:00:00+01:00",
        },
        headers=MS2_HEADERS,
    )

    assert response.status_code == 422


def test_rejects_invalid_doctor_uuid(internal_api_context):
    client, _ = internal_api_context

    response = client.get(
        build_conflicts_url("not-a-valid-uuid"),
        headers=MS2_HEADERS,
    )

    assert response.status_code == 422


def test_ms5_can_verify_completed_appointment(internal_api_context):
    client, repository = internal_api_context

    doctor_id = uuid4()
    appointment = create_appointment(doctor_id=doctor_id)
    appointment.complete()
    repository.appointments = [appointment]

    response = client.get(
        f"/internal/v1/appointments/{appointment.id}/verify-completion",
        params={"doctor_id": str(doctor_id)},
        headers=MS5_HEADERS,
    )

    assert response.status_code == 200
    assert response.json() == {"is_verified": True}


def test_ms2_cannot_access_completion_verification(internal_api_context):
    client, repository = internal_api_context

    doctor_id = uuid4()
    appointment = create_appointment(doctor_id=doctor_id)
    appointment.complete()
    repository.appointments = [appointment]

    response = client.get(
        f"/internal/v1/appointments/{appointment.id}/verify-completion",
        params={"doctor_id": str(doctor_id)},
        headers=MS2_HEADERS,
    )

    assert response.status_code == 401


def test_completion_endpoint_requires_credentials(internal_api_context):
    client, _ = internal_api_context

    response = client.get(
        f"/internal/v1/appointments/{uuid4()}/verify-completion",
        params={"doctor_id": str(uuid4())},
    )

    assert response.status_code == 401


def test_completion_endpoint_rejects_invalid_token(internal_api_context):
    client, _ = internal_api_context

    response = client.get(
        f"/internal/v1/appointments/{uuid4()}/verify-completion",
        params={"doctor_id": str(uuid4())},
        headers={"Authorization": "Bearer invalid-token"},
    )

    assert response.status_code == 401


def test_returns_false_when_appointment_is_not_completed(
    internal_api_context,
):
    client, repository = internal_api_context

    doctor_id = uuid4()
    appointment = create_appointment(doctor_id=doctor_id)
    repository.appointments = [appointment]

    response = client.get(
        f"/internal/v1/appointments/{appointment.id}/verify-completion",
        params={"doctor_id": str(doctor_id)},
        headers=MS5_HEADERS,
    )

    assert response.status_code == 200
    assert response.json() == {"is_verified": False}


def test_returns_false_when_appointment_belongs_to_another_doctor(
    internal_api_context,
):
    client, repository = internal_api_context

    appointment = create_appointment()
    appointment.complete()
    repository.appointments = [appointment]

    response = client.get(
        f"/internal/v1/appointments/{appointment.id}/verify-completion",
        params={"doctor_id": str(uuid4())},
        headers=MS5_HEADERS,
    )

    assert response.status_code == 200
    assert response.json() == {"is_verified": False}


def test_returns_false_when_appointment_does_not_exist(
    internal_api_context,
):
    client, _ = internal_api_context

    response = client.get(
        f"/internal/v1/appointments/{uuid4()}/verify-completion",
        params={"doctor_id": str(uuid4())},
        headers=MS5_HEADERS,
    )

    assert response.status_code == 200
    assert response.json() == {"is_verified": False}


def test_rejects_invalid_appointment_uuid(internal_api_context):
    client, _ = internal_api_context

    response = client.get(
        "/internal/v1/appointments/not-a-uuid/verify-completion",
        params={"doctor_id": str(uuid4())},
        headers=MS5_HEADERS,
    )

    assert response.status_code == 422


def test_rejects_invalid_doctor_uuid_for_verification(
    internal_api_context,
):
    client, _ = internal_api_context

    response = client.get(
        f"/internal/v1/appointments/{uuid4()}/verify-completion",
        params={"doctor_id": "not-a-uuid"},
        headers=MS5_HEADERS,
    )

    assert response.status_code == 422


def test_returns_service_unavailable_when_ms2_token_is_not_configured(
    internal_api_context,
    monkeypatch,
):
    client, _ = internal_api_context
    monkeypatch.delenv("MS2_INTERNAL_TOKEN")

    response = client.get(
        build_conflicts_url(uuid4()),
        headers=MS2_HEADERS,
    )

    assert response.status_code == 503
