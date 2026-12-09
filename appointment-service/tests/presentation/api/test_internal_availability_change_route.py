from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.application.dto.availability_change_result import (
    AvailabilityChangeResult,
)
from app.main import app
from app.presentation.dependencies.use_cases import (
    get_process_availability_change_use_case,
)


TEST_MS2_TOKEN = "test-ms2-internal-token-" + ("a" * 40)
TEST_MS5_TOKEN = "test-ms5-internal-token-" + ("b" * 40)

MS2_HEADERS = {
    "Authorization": f"Bearer {TEST_MS2_TOKEN}",
}
MS5_HEADERS = {
    "Authorization": f"Bearer {TEST_MS5_TOKEN}",
}


class FakeProcessAvailabilityChangeUseCase:
    def __init__(self):
        self.request = None
        self.result = None

    def execute(self, request):
        self.request = request
        self.result = AvailabilityChangeResult(
            operation_id=request.operation_id,
            success=True,
            cancelled_appointment_ids=(uuid4(),),
        )
        return self.result


@pytest.fixture
def availability_change_api_context(monkeypatch):
    use_case = FakeProcessAvailabilityChangeUseCase()

    monkeypatch.setenv("MS2_INTERNAL_TOKEN", TEST_MS2_TOKEN)
    monkeypatch.setenv("MS5_INTERNAL_TOKEN", TEST_MS5_TOKEN)

    original_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[
        get_process_availability_change_use_case
    ] = lambda: use_case

    try:
        with TestClient(app) as client:
            yield client, use_case
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original_overrides)


def build_payload(operation_id=None):
    return {
        "operation_id": str(operation_id or uuid4()),
        "affected_periods": [
            {
                "start_at": "2027-03-15T10:00:00+01:00",
                "end_at": "2027-03-15T11:00:00+01:00",
            }
        ],
    }


def build_url(doctor_id):
    return (
        f"/internal/v1/appointments/doctors/"
        f"{doctor_id}/availability-changes"
    )


def test_ms2_can_process_availability_change(
    availability_change_api_context,
):
    from uuid import UUID

    client, use_case = availability_change_api_context
    doctor_id = uuid4()
    payload = build_payload()

    response = client.post(
        build_url(doctor_id),
        json=payload,
        headers=MS2_HEADERS,
    )

    assert response.status_code == 200
    response_body = response.json()

    assert response_body["operation_id"] == payload["operation_id"]
    assert response_body["success"] is True
    assert len(response_body["cancelled_appointment_ids"]) == 1

    assert use_case.request.doctor_id == doctor_id
    assert use_case.request.operation_id == UUID(payload["operation_id"])
    assert use_case.request.affected_periods[0].start_at == datetime.fromisoformat(
    "2027-03-15T10:00:00+01:00"
  )


def test_ms5_cannot_process_availability_change(
    availability_change_api_context,
):
    client, _ = availability_change_api_context

    response = client.post(
        build_url(uuid4()),
        json=build_payload(),
        headers=MS5_HEADERS,
    )

    assert response.status_code == 401


def test_availability_change_requires_credentials(
    availability_change_api_context,
):
    client, _ = availability_change_api_context

    response = client.post(
        build_url(uuid4()),
        json=build_payload(),
    )

    assert response.status_code == 401


def test_availability_change_rejects_timezone_naive_period(
    availability_change_api_context,
):
    client, _ = availability_change_api_context
    payload = build_payload()
    payload["affected_periods"][0]["start_at"] = "2027-03-15T10:00:00"

    response = client.post(
        build_url(uuid4()),
        json=payload,
        headers=MS2_HEADERS,
    )

    assert response.status_code == 422


def test_availability_change_rejects_invalid_period(
    availability_change_api_context,
):
    client, _ = availability_change_api_context
    payload = build_payload()
    payload["affected_periods"][0] = {
        "start_at": "2027-03-15T11:00:00+01:00",
        "end_at": "2027-03-15T10:00:00+01:00",
    }

    response = client.post(
        build_url(uuid4()),
        json=payload,
        headers=MS2_HEADERS,
    )

    assert response.status_code == 422


def test_availability_change_rejects_empty_periods(
    availability_change_api_context,
):
    client, _ = availability_change_api_context
    payload = build_payload()
    payload["affected_periods"] = []

    response = client.post(
        build_url(uuid4()),
        json=payload,
        headers=MS2_HEADERS,
    )

    assert response.status_code == 422


def test_availability_change_rejects_invalid_doctor_id(
    availability_change_api_context,
):
    client, _ = availability_change_api_context

    response = client.post(
        build_url("not-a-uuid"),
        json=build_payload(),
        headers=MS2_HEADERS,
    )

    assert response.status_code == 422