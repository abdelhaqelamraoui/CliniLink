from decimal import Decimal
from uuid import uuid4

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
    TEST_PATIENT_ID,
    get_test_authenticated_user,
)


class FakeAppointmentRepository:
    def __init__(self):
        self.saved_appointment = None

    def save(self, appointment):
        self.saved_appointment = appointment

    def get_by_id(self, appointment_id):
        if (
            self.saved_appointment is not None
            and self.saved_appointment.id == appointment_id
        ):
            return self.saved_appointment

        return None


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


class IdempotentTestClient(TestClient):
    def post(self, url, *args, **kwargs):
        headers = dict(kwargs.pop("headers", {}) or {})
        headers.setdefault("Idempotency-Key", str(uuid4()))
        kwargs["headers"] = headers
        return super().post(url, *args, **kwargs)


class FakeOutboxRepository:
    def __init__(self):
        self.events = []

    def add(self, event):
        self.events.append(event)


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
def api_context():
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
    app.dependency_overrides[get_appointment_use_case] = (
        lambda: GetAppointmentUseCase(repository)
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


def create_request_body():
    return {
        "doctor_id": str(TEST_DOCTOR_ID),
        "facility_id": str(uuid4()),
        "start_at": "2027-03-15T10:00:00+01:00",
        "end_at": "2027-03-15T10:30:00+01:00",
    }


def cancel_request_body():
    return {
        "cancellation_reason": "Patient requested cancellation",
    }


def reschedule_request_body():
    return {
        "new_start_at": "2027-03-16T14:00:00+01:00",
        "new_end_at": "2027-03-16T14:30:00+01:00",
    }


def test_create_appointment_returns_reserved_appointment(api_context):
    client, repository, unit_of_work, availability_service = api_context

    response = client.post(
        "/api/v1/appointments",
        json=create_request_body(),
    )

    assert response.status_code == 201
    body = response.json()

    assert body["patient_id"] == str(TEST_PATIENT_ID)
    assert body["doctor_id"] == str(TEST_DOCTOR_ID)
    assert body["status"] == "RESERVED"
    assert body["price"] == {"amount": "50.00", "currency": "EUR"}
    assert repository.saved_appointment is not None
    assert unit_of_work.committed is True
    assert unit_of_work.rolled_back is False


def test_create_appointment_returns_rejected_when_doctor_unavailable(
    api_context,
):
    client, repository, unit_of_work, availability_service = api_context
    availability_service.result = AvailabilityResult(
        is_available=False,
        consultation_price=None,
    )

    response = client.post(
        "/api/v1/appointments",
        json=create_request_body(),
    )

    assert response.status_code == 201
    body = response.json()

    assert body["status"] == "REJECTED"
    assert body["price"] is None
    assert repository.saved_appointment is not None
    assert unit_of_work.committed is True
    assert unit_of_work.rolled_back is False


def test_create_appointment_rejects_timezone_naive_datetimes(api_context):
    client, repository, unit_of_work, availability_service = api_context
    request_body = create_request_body()
    request_body["start_at"] = "2027-03-15T10:00:00"

    response = client.post("/api/v1/appointments", json=request_body)

    assert response.status_code == 422
    assert repository.saved_appointment is None
    assert unit_of_work.committed is False
    assert unit_of_work.rolled_back is False


def test_create_appointment_rejects_client_supplied_patient_id(api_context):
    client, repository, unit_of_work, availability_service = api_context
    request_body = create_request_body()
    request_body["patient_id"] = str(uuid4())

    response = client.post("/api/v1/appointments", json=request_body)

    assert response.status_code == 422
    assert repository.saved_appointment is None


def test_get_appointment_returns_existing_appointment(api_context):
    client, repository, unit_of_work, availability_service = api_context
    create_response = client.post(
        "/api/v1/appointments",
        json=create_request_body(),
    )

    assert create_response.status_code == 201
    appointment_id = create_response.json()["id"]

    response = client.get(f"/api/v1/appointments/{appointment_id}")

    assert response.status_code == 200
    assert response.json() == create_response.json()


def test_get_appointment_returns_404_when_not_found(api_context):
    client, repository, unit_of_work, availability_service = api_context

    response = client.get(f"/api/v1/appointments/{uuid4()}")

    assert response.status_code == 404
    assert response.json()["detail"] == "Appointment not found."


def test_get_appointment_rejects_invalid_uuid(api_context):
    client, repository, unit_of_work, availability_service = api_context

    response = client.get("/api/v1/appointments/not-a-valid-uuid")

    assert response.status_code == 422


def test_cancel_appointment_returns_cancelled_appointment(api_context):
    client, repository, unit_of_work, availability_service = api_context
    create_response = client.post(
        "/api/v1/appointments",
        json=create_request_body(),
    )

    assert create_response.status_code == 201
    appointment_id = create_response.json()["id"]

    response = client.post(
        f"/api/v1/appointments/{appointment_id}/cancel",
        json=cancel_request_body(),
    )

    assert response.status_code == 200
    body = response.json()

    assert body["id"] == appointment_id
    assert body["status"] == "CANCELLED"
    assert body["cancellation_reason"] == "Patient requested cancellation"
    assert body["cancelled_by"] == str(TEST_PATIENT_ID)
    assert body["version"] == 2
    assert unit_of_work.committed is True
    assert unit_of_work.rolled_back is False


def test_cancel_appointment_returns_404_when_not_found(api_context):
    client, repository, unit_of_work, availability_service = api_context

    response = client.post(
        f"/api/v1/appointments/{uuid4()}/cancel",
        json=cancel_request_body(),
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Appointment not found."


def test_cancel_appointment_rejects_empty_reason(api_context):
    client, repository, unit_of_work, availability_service = api_context
    request_body = cancel_request_body()
    request_body["cancellation_reason"] = "   "

    response = client.post(
        f"/api/v1/appointments/{uuid4()}/cancel",
        json=request_body,
    )

    assert response.status_code == 422


def test_cancel_appointment_rejects_client_supplied_cancelled_by(api_context):
    client, repository, unit_of_work, availability_service = api_context
    request_body = cancel_request_body()
    request_body["cancelled_by"] = str(uuid4())

    response = client.post(
        f"/api/v1/appointments/{uuid4()}/cancel",
        json=request_body,
    )

    assert response.status_code == 422


def test_cancel_appointment_rejects_non_reserved_appointment(api_context):
    client, repository, unit_of_work, availability_service = api_context
    availability_service.result = AvailabilityResult(
        is_available=False,
        consultation_price=None,
    )

    create_response = client.post(
        "/api/v1/appointments",
        json=create_request_body(),
    )

    assert create_response.status_code == 201
    assert create_response.json()["status"] == "REJECTED"
    appointment_id = create_response.json()["id"]

    response = client.post(
        f"/api/v1/appointments/{appointment_id}/cancel",
        json=cancel_request_body(),
    )

    assert response.status_code == 409
    assert unit_of_work.rolled_back is True


def test_reschedule_appointment_returns_rescheduled_appointment(api_context):
    client, repository, unit_of_work, availability_service = api_context
    create_response = client.post(
        "/api/v1/appointments",
        json=create_request_body(),
    )

    assert create_response.status_code == 201
    appointment_id = create_response.json()["id"]
    original_price = create_response.json()["price"]

    response = client.post(
        f"/api/v1/appointments/{appointment_id}/reschedule",
        json=reschedule_request_body(),
    )

    assert response.status_code == 200
    body = response.json()

    assert body["id"] == appointment_id
    assert body["status"] == "RESERVED"
    assert body["start_at"].startswith("2027-03-16T14:00:00")
    assert body["end_at"].startswith("2027-03-16T14:30:00")
    assert body["price"] == original_price
    assert body["version"] == 2
    assert unit_of_work.committed is True
    assert unit_of_work.rolled_back is False


def test_reschedule_appointment_returns_404_when_not_found(api_context):
    client, repository, unit_of_work, availability_service = api_context

    response = client.post(
        f"/api/v1/appointments/{uuid4()}/reschedule",
        json=reschedule_request_body(),
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Appointment not found."


def test_reschedule_appointment_returns_409_when_doctor_unavailable(
    api_context,
):
    client, repository, unit_of_work, availability_service = api_context
    create_response = client.post(
        "/api/v1/appointments",
        json=create_request_body(),
    )

    assert create_response.status_code == 201
    appointment_id = create_response.json()["id"]
    original_start = create_response.json()["start_at"]
    original_end = create_response.json()["end_at"]

    availability_service.result = AvailabilityResult(
        is_available=False,
        consultation_price=None,
    )

    response = client.post(
        f"/api/v1/appointments/{appointment_id}/reschedule",
        json=reschedule_request_body(),
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "The doctor is unavailable."

    appointment = repository.saved_appointment
    assert appointment.start_at.isoformat() == original_start.replace(
        "Z", "+00:00"
    )
    assert appointment.end_at.isoformat() == original_end.replace(
        "Z", "+00:00"
    )
    assert unit_of_work.rolled_back is True


def test_reschedule_appointment_rejects_timezone_naive_datetimes(api_context):
    client, repository, unit_of_work, availability_service = api_context
    request_body = reschedule_request_body()
    request_body["new_start_at"] = "2027-03-16T14:00:00"

    response = client.post(
        f"/api/v1/appointments/{uuid4()}/reschedule",
        json=request_body,
    )

    assert response.status_code == 422


def test_reschedule_appointment_rejects_invalid_uuid(api_context):
    client, repository, unit_of_work, availability_service = api_context

    response = client.post(
        "/api/v1/appointments/not-a-valid-uuid/reschedule",
        json=reschedule_request_body(),
    )

    assert response.status_code == 422


def test_complete_appointment_returns_completed_appointment(api_context):
    client, repository, unit_of_work, availability_service = api_context
    create_response = client.post(
        "/api/v1/appointments",
        json=create_request_body(),
    )

    assert create_response.status_code == 201
    appointment_id = create_response.json()["id"]

    response = client.post(
        f"/api/v1/appointments/{appointment_id}/complete",
    )

    assert response.status_code == 200
    body = response.json()

    assert body["id"] == appointment_id
    assert body["status"] == "COMPLETED"
    assert body["version"] == 2
    assert unit_of_work.committed is True
    assert unit_of_work.rolled_back is False


def test_complete_appointment_returns_404_when_not_found(api_context):
    client, repository, unit_of_work, availability_service = api_context

    response = client.post(
        f"/api/v1/appointments/{uuid4()}/complete",
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Appointment not found."
    assert unit_of_work.rolled_back is True


def test_complete_appointment_rejects_cancelled_appointment(api_context):
    client, repository, unit_of_work, availability_service = api_context
    create_response = client.post(
        "/api/v1/appointments",
        json=create_request_body(),
    )

    assert create_response.status_code == 201
    appointment_id = create_response.json()["id"]

    cancel_response = client.post(
        f"/api/v1/appointments/{appointment_id}/cancel",
        json=cancel_request_body(),
    )

    assert cancel_response.status_code == 200
    assert cancel_response.json()["status"] == "CANCELLED"

    response = client.post(
        f"/api/v1/appointments/{appointment_id}/complete",
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "The requested appointment operation cannot be completed."
    )
    assert unit_of_work.rolled_back is True


def test_complete_appointment_rejects_invalid_uuid(api_context):
    client, repository, unit_of_work, availability_service = api_context

    response = client.post(
        "/api/v1/appointments/not-a-valid-uuid/complete",
    )

    assert response.status_code == 422


def test_reschedule_appointment_does_not_accept_put(api_context):
    client, repository, unit_of_work, availability_service = api_context

    response = client.put(
        f"/api/v1/appointments/{uuid4()}/reschedule",
        json=reschedule_request_body(),
    )

    assert response.status_code == 405