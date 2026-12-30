import asyncio
from uuid import uuid4

import httpx
import pytest

from app.infrastructure.integrations.ms6_ratings_client import (
    MS6RatingsClient,
    RatingsNotFound,
    RatingsServiceUnavailable,
)


def test_returns_ms6_json_response(monkeypatch):
    doctor_id = uuid4()
    expected = {
        "average_rating": 4.7,
        "rating_count": 12,
        "reviews": [],
    }

    async def mock_get(self, url, **kwargs):
        assert str(doctor_id) in url
        return httpx.Response(200, json=expected)

    monkeypatch.setattr(httpx.AsyncClient, "get", mock_get)

    client = MS6RatingsClient(
        "http://ms6.test/doctors/{doctor_id}/ratings"
    )

    result = asyncio.run(client.get_doctor_ratings(doctor_id))

    assert result == expected


def test_raises_not_found_when_ms6_returns_404(monkeypatch):
    async def mock_get(self, url, **kwargs):
        return httpx.Response(404)

    monkeypatch.setattr(httpx.AsyncClient, "get", mock_get)

    client = MS6RatingsClient(
        "http://ms6.test/doctors/{doctor_id}/ratings"
    )

    with pytest.raises(RatingsNotFound):
        asyncio.run(client.get_doctor_ratings(uuid4()))


def test_raises_unavailable_when_ms6_returns_503(monkeypatch):
    async def mock_get(self, url, **kwargs):
        return httpx.Response(503)

    monkeypatch.setattr(httpx.AsyncClient, "get", mock_get)

    client = MS6RatingsClient(
        "http://ms6.test/doctors/{doctor_id}/ratings"
    )

    with pytest.raises(RatingsServiceUnavailable):
        asyncio.run(client.get_doctor_ratings(uuid4()))


def test_raises_unavailable_on_timeout(monkeypatch):
    async def mock_get(self, url, **kwargs):
        raise httpx.TimeoutException("Timed out")

    monkeypatch.setattr(httpx.AsyncClient, "get", mock_get)

    client = MS6RatingsClient(
        "http://ms6.test/doctors/{doctor_id}/ratings"
    )

    with pytest.raises(RatingsServiceUnavailable):
        asyncio.run(client.get_doctor_ratings(uuid4()))


def test_requires_doctor_id_placeholder():
    with pytest.raises(ValueError):
        MS6RatingsClient("http://ms6.test/ratings")


def test_missing_ms6_configuration_returns_unavailable():
    client = MS6RatingsClient(None)

    with pytest.raises(RatingsServiceUnavailable):
        asyncio.run(client.get_doctor_ratings(uuid4()))