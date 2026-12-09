from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.application.use_cases.get_patient_appointments import (
    GetPatientAppointmentsUseCase,
)
from app.domain.entities.appointment import Appointment
from app.domain.enums.appointment_status import AppointmentStatus
from app.domain.value_objects.money import Money
from app.main import app
from app.presentation.dependencies.use_cases import (
    get_patient_appointments_use_case,
)


class FakeAppointmentRepository:
    def __init__(self, appointments=None):
        self.appointments = appointments or []

    def find_by_patient_id(self, patient_id: UUID):
        return [
            appointment
            for appointment in self.appointments
            if appointment.patient_id == patient_id
        ]


@pytest.fixture
def patient_api_context():
    patient_id = uuid4()

    appointment = Appointment.reconstitute(
        id=uuid4(),
        patient_id=patient_id,
        doctor_id=uuid4(),
        facility_id=uuid4(),
        start_at=datetime(2027, 3, 15, 10, 0, tzinfo=timezone.utc),
        end_at=datetime(2027, 3, 15, 10, 30, tzinfo=timezone.utc),
        price=Money(Decimal("50.00"), "EUR"),
        status=AppointmentStatus.RESERVED,
        version=1,
    )

    repository = FakeAppointmentRepository([appointment])
    use_case = GetPatientAppointmentsUseCase(repository)

    original_overrides = app.dependency_overrides.copy()

    app.dependency_overrides[
        get_patient_appointments_use_case
    ] = lambda: use_case

    try:
        with TestClient(app) as client:
            yield client, patient_id, repository
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original_overrides)


def test_get_patient_appointments_returns_appointment_history(
    patient_api_context,
):
    client, patient_id, repository = patient_api_context

    response = client.get(
        f"/api/v1/patients/{patient_id}/appointments"
    )

    assert response.status_code == 200

    body = response.json()

    assert len(body) == 1
    assert body[0]["patient_id"] == str(patient_id)
    assert body[0]["status"] == "RESERVED"
    assert body[0]["price"] == {
        "amount": "50.00",
        "currency": "EUR",
    }


def test_get_patient_appointments_returns_empty_list_when_none_exist(
    patient_api_context,
):
    client, patient_id, repository = patient_api_context

    repository.appointments = []

    response = client.get(
        f"/api/v1/patients/{patient_id}/appointments"
    )

    assert response.status_code == 200
    assert response.json() == []


def test_get_patient_appointments_rejects_invalid_uuid(
    patient_api_context,
):
    client, patient_id, repository = patient_api_context

    response = client.get(
        "/api/v1/patients/not-a-valid-uuid/appointments"
    )

    assert response.status_code == 422