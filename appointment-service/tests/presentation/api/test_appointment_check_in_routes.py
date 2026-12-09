from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.application.dto.availability_result import AvailabilityResult
from app.application.interfaces.availability_service import (
    AvailabilityService,
)
from app.domain.value_objects.money import Money
from app.main import app
from app.presentation.dependencies.authentication import get_current_user
from app.presentation.dependencies.availability_service import (
    get_availability_service,
)
from app.presentation.dependencies.unit_of_work import get_unit_of_work
from tests.presentation.api.auth_test_helpers import (
    TEST_DOCTOR_ID,
    TEST_PATIENT_ID,
    get_test_authenticated_user,
)


class FakeAppointmentRepository:
    def __init__(self):
        self.appointments = {}
        self.saved_appointment = None

    def save(self, appointment):
        self.appointments[appointment.id] = appointment
        self.saved_appointment = appointment

    def get_by_id(self, appointment_id):
        return self.appointments.get(appointment_id)


class FakeIdempotencyRepository:
    def __init__(self):
        self.records = {}

    def get(self, operation, idempotency_key):
        return self.records.get((operation, idempotency_key))

    def register(self, operation, idempotency_key, request_hash):
        self.records[(operation, idempotency_key)] = {
            "request_hash": request_hash,
            "response_body": None,
            "response_status": None,
        }

    def save_response(
        self,
        operation,
        idempotency_key,
        response_body,
        response_status,
    ):
        record = self.records[(operation, idempotency_key)]
        record["response_body"] = response_body
        record["response_status"] = response_status


class FakeOutboxRepository:
    def __init__(self):
        self.events = []

    def add(self, event):
        self.events.append(event)


class IdempotentTestClient(TestClient):
    def post(self, url, *args, **kwargs):
        headers = dict(kwargs.pop("headers", {}) or {})
        headers.setdefault("Idempotency-Key", str(uuid4()))
        kwargs["headers"] = headers
        return super().post(url, *args, **kwargs)


class FakeUnitOfWork:
    def __init__(self, repository):
        self.appointment_repository = repository
        self.idempotency_repository = FakeIdempotencyRepository()
        self.outbox_repository = FakeOutboxRepository()
        self.committed = False
        self.rolled_back = False

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


class FakeAvailabilityService(AvailabilityService):
    def __init__(self, result):
        self.result = result

    def check_availability(self, doctor_id, start_at, end_at):
        return self.result


@pytest.fixture
def check_in_api_context():
    repository = FakeAppointmentRepository()
    unit_of_work = FakeUnitOfWork(repository)

    availability_service = FakeAvailabilityService(
        AvailabilityResult(
            is_available=True,
            consultation_price=Money(Decimal("50.00"), "EUR"),
        )
    )

    original_overrides = app.dependency_overrides.copy()

    app.dependency_overrides[get_unit_of_work] = lambda: unit_of_work
    app.dependency_overrides[get_availability_service] = (
        lambda: availability_service
    )
    app.dependency_overrides[get_current_user] = (
        get_test_authenticated_user
    )

    try:
        with IdempotentTestClient(app) as client:
            yield client, repository, unit_of_work, availability_service
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original_overrides)


def create_appointment(client):
    response = client.post(
        "/api/v1/appointments",
        json={
            "doctor_id": str(TEST_DOCTOR_ID),
            "facility_id": str(uuid4()),
            "start_at": "2027-03-15T10:00:00+01:00",
            "end_at": "2027-03-15T10:30:00+01:00",
        },
    )

    assert response.status_code == 201
    assert response.json()["patient_id"] == str(TEST_PATIENT_ID)
    return response.json()


def test_check_in_appointment_successfully(check_in_api_context):
    client, repository, unit_of_work, availability_service = (
        check_in_api_context
    )

    created = create_appointment(client)
    appointment_id = created["id"]

    response = client.post(
        f"/api/v1/appointments/{appointment_id}/check-in"
    )

    assert response.status_code == 200
    body = response.json()

    assert body["id"] == appointment_id
    assert body["status"] == "RESERVED"
    assert body["checked_in_at"] is not None
    assert body["version"] == 2
    assert repository.saved_appointment.checked_in_at is not None
    assert unit_of_work.committed is True
    assert unit_of_work.rolled_back is False


def test_check_in_appointment_returns_404_when_not_found(
    check_in_api_context,
):
    client, repository, unit_of_work, availability_service = (
        check_in_api_context
    )

    response = client.post(
        f"/api/v1/appointments/{uuid4()}/check-in"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Appointment not found."
    assert unit_of_work.committed is False
    assert unit_of_work.rolled_back is True


def test_check_in_rejected_appointment_returns_409(
    check_in_api_context,
):
    client, repository, unit_of_work, availability_service = (
        check_in_api_context
    )

    availability_service.result = AvailabilityResult(
        is_available=False,
        consultation_price=None,
    )

    created = create_appointment(client)
    appointment_id = created["id"]

    assert created["status"] == "REJECTED"

    response = client.post(
        f"/api/v1/appointments/{appointment_id}/check-in"
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "The requested appointment operation cannot be completed."
    )
    assert unit_of_work.rolled_back is True


def test_duplicate_check_in_returns_409(check_in_api_context):
    client, repository, unit_of_work, availability_service = (
        check_in_api_context
    )

    created = create_appointment(client)
    appointment_id = created["id"]

    first_response = client.post(
        f"/api/v1/appointments/{appointment_id}/check-in"
    )

    assert first_response.status_code == 200
    original_checked_in_at = first_response.json()["checked_in_at"]

    second_response = client.post(
        f"/api/v1/appointments/{appointment_id}/check-in"
    )

    assert second_response.status_code == 409
    assert second_response.json()["detail"] == (
        "The requested appointment operation cannot be completed."
    )
    assert repository.saved_appointment.checked_in_at.isoformat().replace(
        "+00:00", "Z"
    ) == original_checked_in_at
    assert repository.saved_appointment.version == 2


def test_check_in_rejects_invalid_appointment_uuid(
    check_in_api_context,
):
    client, repository, unit_of_work, availability_service = (
        check_in_api_context
    )

    response = client.post(
        "/api/v1/appointments/not-a-valid-uuid/check-in"
    )

    assert response.status_code == 422