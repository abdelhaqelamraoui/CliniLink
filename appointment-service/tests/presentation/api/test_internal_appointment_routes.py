
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.presentation.dependencies.appointment_repository import (
    get_appointment_repository,
)


class FakeAppointmentRepository:
    def __init__(self, appointments=None):
        self.appointments = appointments or []

    def find_reserved_overlapping_period(
        self,
        doctor_id,
        start_at,
        end_at,
    ):
        return self.appointments


@pytest.fixture
def internal_api_context():
    repository = FakeAppointmentRepository()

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


def build_url(doctor_id):
    return (
        f"/internal/v1/appointments/doctors/{doctor_id}/conflicts"
        "?start_at=2027-03-15T10:00:00%2B01:00"
        "&end_at=2027-03-15T11:00:00%2B01:00"
    )


def test_returns_true_when_reserved_appointments_overlap(
    internal_api_context,
):
    client, repository = internal_api_context
    repository.appointments = [object()]

    response = client.get(build_url(uuid4()))

    assert response.status_code == 200
    assert response.json() == {"has_conflicts": True}


def test_returns_false_when_no_reserved_appointments_overlap(
    internal_api_context,
):
    client, repository = internal_api_context

    response = client.get(build_url(uuid4()))

    assert response.status_code == 200
    assert response.json() == {"has_conflicts": False}


def test_rejects_timezone_naive_period(internal_api_context):
    client, repository = internal_api_context
    doctor_id = uuid4()

    response = client.get(
        f"/internal/v1/appointments/doctors/{doctor_id}/conflicts",
        params={
            "start_at": "2027-03-15T10:00:00",
            "end_at": "2027-03-15T11:00:00",
        },
    )

    assert response.status_code == 422


def test_rejects_invalid_period(internal_api_context):
    client, repository = internal_api_context
    doctor_id = uuid4()

    response = client.get(
        f"/internal/v1/appointments/doctors/{doctor_id}/conflicts",
        params={
            "start_at": "2027-03-15T11:00:00+01:00",
            "end_at": "2027-03-15T10:00:00+01:00",
        },
    )

    assert response.status_code == 422


def test_rejects_invalid_doctor_uuid(internal_api_context):
    client, repository = internal_api_context

    response = client.get(build_url("not-a-valid-uuid"))

    assert response.status_code == 422
