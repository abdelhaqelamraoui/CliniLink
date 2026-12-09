from uuid import UUID

import httpx
import pytest

from app.application.exceptions.doctor_profile_service_unavailable_error import (
    DoctorProfileServiceUnavailableError,
)
from app.infrastructure.external_services.ms2_doctor_profile_client import (
    MS2DoctorProfileClient,
)


DOCTOR_ID = UUID("22222222-2222-4222-8222-222222222222")
INTERNAL_TOKEN = "test-ms3-to-ms2-internal-token-123456789"


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


def test_get_timezone_returns_validated_timezone(monkeypatch):
    captured = {}

    def fake_get(url, headers, timeout):
        captured["url"] = url
        captured["headers"] = headers
        captured["timeout"] = timeout

        return FakeResponse(
            {
                "doctor_id": str(DOCTOR_ID),
                "timezone": "Europe/Paris",
            }
        )

    monkeypatch.setattr(
        "app.infrastructure.external_services.ms2_doctor_profile_client.httpx.get",
        fake_get,
    )

    client = MS2DoctorProfileClient(
        base_url="http://localhost:8002",
        internal_token=INTERNAL_TOKEN,
        timeout=3.0,
    )

    result = client.get_timezone(DOCTOR_ID)

    assert result == "Europe/Paris"
    assert captured["url"] == (
        f"http://localhost:8002/internal/v1/doctors/{DOCTOR_ID}/profile"
    )
    assert captured["headers"]["Authorization"] == (
        f"Bearer {INTERNAL_TOKEN}"
    )
    assert "X-Correlation-ID" in captured["headers"]
    assert captured["timeout"] == 3.0


def test_get_timezone_rejects_missing_internal_token():
    client = MS2DoctorProfileClient(
        base_url="http://localhost:8002",
        internal_token=None,
    )

    with pytest.raises(DoctorProfileServiceUnavailableError):
        client.get_timezone(DOCTOR_ID)


def test_get_timezone_rejects_short_internal_token():
    client = MS2DoctorProfileClient(
        base_url="http://localhost:8002",
        internal_token="too-short",
    )

    with pytest.raises(DoctorProfileServiceUnavailableError):
        client.get_timezone(DOCTOR_ID)


def test_get_timezone_maps_http_errors_to_service_unavailable(
    monkeypatch,
):
    def fake_get(url, headers, timeout):
        request = httpx.Request("GET", url)
        raise httpx.ConnectError(
            "MS2 is unavailable",
            request=request,
        )

    monkeypatch.setattr(
        "app.infrastructure.external_services.ms2_doctor_profile_client.httpx.get",
        fake_get,
    )

    client = MS2DoctorProfileClient(
        base_url="http://localhost:8002",
        internal_token=INTERNAL_TOKEN,
    )

    with pytest.raises(DoctorProfileServiceUnavailableError):
        client.get_timezone(DOCTOR_ID)


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"doctor_id": str(DOCTOR_ID), "timezone": ""},
        {"doctor_id": str(DOCTOR_ID), "timezone": "Not/A_Timezone"},
        {
            "doctor_id": "33333333-3333-4333-8333-333333333333",
            "timezone": "Europe/Paris",
        },
        ["not", "an", "object"],
    ],
)
def test_get_timezone_rejects_invalid_ms2_responses(
    monkeypatch,
    payload,
):
    monkeypatch.setattr(
        "app.infrastructure.external_services.ms2_doctor_profile_client.httpx.get",
        lambda url, headers, timeout: FakeResponse(payload),
    )

    client = MS2DoctorProfileClient(
        base_url="http://localhost:8002",
        internal_token=INTERNAL_TOKEN,
    )

    with pytest.raises(DoctorProfileServiceUnavailableError):
        client.get_timezone(DOCTOR_ID)