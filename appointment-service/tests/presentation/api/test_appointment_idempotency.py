from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.application.dto.availability_result import AvailabilityResult
from app.application.interfaces.availability_service import (
    AvailabilityService,
)
from app.application.use_cases.get_appointment import (
    GetAppointmentUseCase,
)
from app.domain.value_objects.money import Money
from app.main import app
from app.presentation.dependencies.authentication import get_current_user
from app.presentation.dependencies.availability_service import (
    get_availability_service,
)
from app.presentation.dependencies.unit_of_work import get_unit_of_work
from app.presentation.dependencies.use_cases import (
    get_appointment_use_case,
)
from tests.presentation.api.auth_test_helpers import (
    TEST_DOCTOR_ID,
    get_test_authenticated_user,
)


class FakeAppointmentRepository:
    def __init__(self):
        self.appointments = {}

    def save(self, appointment):
        self.appointments[appointment.id] = appointment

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


class FakeUnitOfWork:
    def __init__(self, appointment_repository):
        self.appointment_repository = appointment_repository
        self.idempotency_repository = FakeIdempotencyRepository()
        self.outbox_repository = FakeOutboxRepository()
        self.committed = False
        self.rolled_back = False

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


class FakeAvailabilityService(AvailabilityService):
    def check_availability(self, doctor_id, start_at, end_at):
        return AvailabilityResult(
            is_available=True,
            consultation_price=Money(Decimal("50.00"), "EUR"),
        )


@pytest.fixture
def api_context():
    appointment_repository = FakeAppointmentRepository()
    unit_of_work = FakeUnitOfWork(appointment_repository)
    availability_service = FakeAvailabilityService()

    original_overrides = app.dependency_overrides.copy()

    app.dependency_overrides[get_unit_of_work] = lambda: unit_of_work
    app.dependency_overrides[get_availability_service] = (
        lambda: availability_service
    )
    app.dependency_overrides[get_appointment_use_case] = (
        lambda: GetAppointmentUseCase(appointment_repository)
    )
    app.dependency_overrides[get_current_user] = (
        get_test_authenticated_user
    )

    try:
        with TestClient(app) as client:
            yield client, appointment_repository, unit_of_work
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original_overrides)


def create_request_body():
    return {
        "doctor_id": str(TEST_DOCTOR_ID),
        "facility_id": str(uuid4()),
        "start_at": "2027-03-15T10:00:00+01:00",
        "end_at": "2027-03-15T10:30:00+01:00",
    }


def test_same_create_request_and_key_replays_original_response(
    api_context,
):
    client, repository, unit_of_work = api_context

    idempotency_key = str(uuid4())
    request_body = create_request_body()
    headers = {"Idempotency-Key": idempotency_key}

    first_response = client.post(
        "/api/v1/appointments",
        json=request_body,
        headers=headers,
    )

    assert first_response.status_code == 201
    original_response_body = first_response.json()
    assert len(repository.appointments) == 1

    second_response = client.post(
        "/api/v1/appointments",
        json=request_body,
        headers=headers,
    )

    assert second_response.status_code == 201
    assert second_response.json() == original_response_body
    assert len(repository.appointments) == 1

    record = unit_of_work.idempotency_repository.get(
        "appointments.create",
        UUID(idempotency_key),
    )
    assert record["response_status"] == 201


def test_reusing_create_key_with_different_payload_returns_422(
    api_context,
):
    client, repository, unit_of_work = api_context

    idempotency_key = str(uuid4())
    headers = {"Idempotency-Key": idempotency_key}

    first_response = client.post(
        "/api/v1/appointments",
        json=create_request_body(),
        headers=headers,
    )

    assert first_response.status_code == 201
    assert len(repository.appointments) == 1

    different_request = create_request_body()

    second_response = client.post(
        "/api/v1/appointments",
        json=different_request,
        headers=headers,
    )

    assert second_response.status_code == 422
    assert second_response.json()["code"] == "IDEMPOTENCY_KEY_REUSED"
    assert len(repository.appointments) == 1


def test_check_in_retry_with_same_key_replays_original_response(
    api_context,
):
    client, repository, unit_of_work = api_context

    create_response = client.post(
        "/api/v1/appointments",
        json=create_request_body(),
        headers={"Idempotency-Key": str(uuid4())},
    )

    assert create_response.status_code == 201

    appointment_id = create_response.json()["id"]
    headers = {"Idempotency-Key": str(uuid4())}
    endpoint = f"/api/v1/appointments/{appointment_id}/check-in"

    first_response = client.post(endpoint, headers=headers)

    assert first_response.status_code == 200
    original_response_body = first_response.json()

    second_response = client.post(endpoint, headers=headers)

    assert second_response.status_code == 200
    assert second_response.json() == original_response_body

    appointment = repository.get_by_id(UUID(appointment_id))
    assert appointment.version == 2
    assert appointment.checked_in_at is not None


def test_missing_idempotency_key_returns_422(api_context):
    client, repository, unit_of_work = api_context

    response = client.post(
        "/api/v1/appointments",
        json=create_request_body(),
    )

    assert response.status_code == 422
    assert repository.appointments == {}


def test_invalid_idempotency_key_returns_422(api_context):
    client, repository, unit_of_work = api_context

    response = client.post(
        "/api/v1/appointments",
        json=create_request_body(),
        headers={"Idempotency-Key": "not-a-uuid"},
    )

    assert response.status_code == 422
    assert repository.appointments == {}