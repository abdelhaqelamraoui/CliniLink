
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import httpx
import pytest

from app.application.exceptions.availability_service_unavailable_error import (
    AvailabilityServiceUnavailableError,
)
from app.infrastructure.external_services.ms2_availability_client import (
    MS2AvailabilityClient,
)
from app.infrastructure.observability.correlation_context import (
    correlation_id_context,
)


INTERNAL_TOKEN = "test-ms3-to-ms2-internal-token-123456789"


@pytest.fixture
def doctor_id():
    return uuid4()


@pytest.fixture
def appointment_period():
    start_at = datetime(2027, 3, 10, 10, 0, tzinfo=timezone.utc)
    end_at = start_at + timedelta(minutes=30)
    return start_at, end_at


@pytest.fixture
def client():
    return MS2AvailabilityClient(
        base_url="http://ms2.test",
        internal_token=INTERNAL_TOKEN,
        timeout=2.0,
    )


def build_response(status_code, payload):
    return httpx.Response(
        status_code,
        json=payload,
        request=httpx.Request("GET", "http://ms2.test"),
    )


def mock_response(monkeypatch, response):
    def fake_get(url, params, timeout, headers):
        return response

    monkeypatch.setattr(
        "app.infrastructure.external_services.ms2_availability_client.httpx.get",
        fake_get,
    )


def test_available_slot_returns_consultation_price(
    monkeypatch, client, doctor_id, appointment_period
):
    start_at, end_at = appointment_period

    mock_response(
        monkeypatch,
        build_response(
            200,
            {
                "is_available": True,
                "consultation_price": {
                    "amount": "60.00",
                    "currency": "EUR",
                },
            },
        ),
    )

    result = client.check_availability(doctor_id, start_at, end_at)

    assert result.is_available is True
    assert result.consultation_price.amount == Decimal("60.00")
    assert result.consultation_price.currency == "EUR"


def test_unavailable_slot_returns_no_price(
    monkeypatch, client, doctor_id, appointment_period
):
    start_at, end_at = appointment_period

    mock_response(
        monkeypatch,
        build_response(
            200,
            {
                "is_available": False,
                "consultation_price": None,
            },
        ),
    )

    result = client.check_availability(doctor_id, start_at, end_at)

    assert result.is_available is False
    assert result.consultation_price is None


def test_http_error_raises_availability_service_unavailable(
    monkeypatch, client, doctor_id, appointment_period
):
    start_at, end_at = appointment_period
    mock_response(monkeypatch, build_response(503, {}))

    with pytest.raises(AvailabilityServiceUnavailableError):
        client.check_availability(doctor_id, start_at, end_at)


def test_connection_error_raises_availability_service_unavailable(
    monkeypatch, client, doctor_id, appointment_period
):
    start_at, end_at = appointment_period

    def fake_get(url, params, timeout, headers):
        raise httpx.ConnectError("Connection failed")

    monkeypatch.setattr(
        "app.infrastructure.external_services.ms2_availability_client.httpx.get",
        fake_get,
    )

    with pytest.raises(AvailabilityServiceUnavailableError):
        client.check_availability(doctor_id, start_at, end_at)


def test_timeout_raises_availability_service_unavailable(
    monkeypatch, client, doctor_id, appointment_period
):
    start_at, end_at = appointment_period

    def fake_get(url, params, timeout, headers):
        raise httpx.TimeoutException("Request timed out")

    monkeypatch.setattr(
        "app.infrastructure.external_services.ms2_availability_client.httpx.get",
        fake_get,
    )

    with pytest.raises(AvailabilityServiceUnavailableError):
        client.check_availability(doctor_id, start_at, end_at)


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"is_available": "yes", "consultation_price": None},
        {"is_available": True, "consultation_price": None},
        {
            "is_available": True,
            "consultation_price": {
                "amount": "invalid",
                "currency": "EUR",
            },
        },
        {
            "is_available": True,
            "consultation_price": {
                "amount": "60.00",
                "currency": "eur",
            },
        },
        {
            "is_available": False,
            "consultation_price": {
                "amount": "60.00",
                "currency": "EUR",
            },
        },
    ],
)
def test_invalid_response_raises_availability_service_unavailable(
    monkeypatch, client, doctor_id, appointment_period, payload
):
    start_at, end_at = appointment_period
    mock_response(monkeypatch, build_response(200, payload))

    with pytest.raises(AvailabilityServiceUnavailableError):
        client.check_availability(doctor_id, start_at, end_at)


def test_naive_datetime_is_rejected(client, doctor_id):
    start_at = datetime(2027, 3, 10, 10, 0)
    end_at = datetime(2027, 3, 10, 10, 30)

    with pytest.raises(ValueError, match="timezone-aware"):
        client.check_availability(doctor_id, start_at, end_at)


@pytest.mark.parametrize(
    "token",
    [
        None,
        "",
        "too-short",
    ],
)
def test_missing_or_short_internal_token_is_rejected(
    token, doctor_id, appointment_period
):
    start_at, end_at = appointment_period

    client = MS2AvailabilityClient(
        base_url="http://ms2.test",
        internal_token=token,
    )

    with pytest.raises(
        AvailabilityServiceUnavailableError,
        match="authentication is not configured",
    ):
        client.check_availability(doctor_id, start_at, end_at)


def test_request_uses_expected_endpoint_parameters_and_headers(
    monkeypatch, client, doctor_id, appointment_period
):
    start_at, end_at = appointment_period
    correlation_id = "a2f6d8b0-7c31-4e95-9a12-3b4c5d6e7f80"
    token = correlation_id_context.set(correlation_id)
    captured = {}

    def fake_get(url, params, timeout, headers):
        captured["url"] = url
        captured["params"] = params
        captured["timeout"] = timeout
        captured["headers"] = headers

        return build_response(
            200,
            {
                "is_available": False,
                "consultation_price": None,
            },
        )

    monkeypatch.setattr(
        "app.infrastructure.external_services.ms2_availability_client.httpx.get",
        fake_get,
    )

    try:
        client.check_availability(doctor_id, start_at, end_at)
    finally:
        correlation_id_context.reset(token)

    assert captured["url"] == (
        f"http://ms2.test/internal/v1/doctors/{doctor_id}/slots/check"
    )
    assert captured["params"] == {
        "start_at": start_at.isoformat(),
        "end_at": end_at.isoformat(),
    }
    assert captured["timeout"] == 2.0
    assert captured["headers"]["X-Correlation-ID"] == correlation_id
    assert captured["headers"]["Authorization"] == (
        f"Bearer {INTERNAL_TOKEN}"
    )


def test_generates_correlation_id_when_context_is_empty(
    monkeypatch, client, doctor_id, appointment_period
):
    start_at, end_at = appointment_period
    captured = {}

    def fake_get(url, params, timeout, headers):
        captured["headers"] = headers

        return build_response(
            200,
            {
                "is_available": False,
                "consultation_price": None,
            },
        )

    monkeypatch.setattr(
        "app.infrastructure.external_services.ms2_availability_client.httpx.get",
        fake_get,
    )

    client.check_availability(doctor_id, start_at, end_at)

    assert "X-Correlation-ID" in captured["headers"]
    assert len(captured["headers"]["X-Correlation-ID"]) == 36
    assert captured["headers"]["Authorization"] == (
        f"Bearer {INTERNAL_TOKEN}"
    )
