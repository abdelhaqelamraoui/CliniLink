from typing import Any
from uuid import UUID

import httpx

from app.application.ports.ratings_client import RatingsClient
from app.infrastructure.persistence.settings import get_settings


class RatingsServiceUnavailable(Exception):
    """MS6 could not provide ratings."""


class RatingsNotFound(Exception):
    """MS6 has no ratings resource for this doctor."""


class MS6RatingsClient(RatingsClient):
    def __init__(
        self,
        url_template: str | None,
        timeout_seconds: float = 3.0,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("Timeout must be greater than zero.")

        if url_template and "{doctor_id}" not in url_template:
            raise ValueError(
                "MS6 ratings URL template must contain {doctor_id}."
            )

        self._url_template = url_template
        self._timeout_seconds = timeout_seconds

    async def get_doctor_ratings(self, doctor_id: UUID) -> Any:
        if not self._url_template:
            raise RatingsServiceUnavailable(
                "MS6 ratings service is not configured."
            )

        url = self._url_template.format(doctor_id=doctor_id)

        try:
            async with httpx.AsyncClient(
                timeout=self._timeout_seconds
            ) as client:
                response = await client.get(
                    url,
                    headers={"Accept": "application/json"},
                )

        except (httpx.TimeoutException, httpx.RequestError) as exc:
            raise RatingsServiceUnavailable from exc

        if response.status_code == 404:
            raise RatingsNotFound

        if response.status_code >= 500:
            raise RatingsServiceUnavailable(
                f"MS6 returned HTTP {response.status_code}."
            )

        if response.status_code >= 400:
            raise RatingsServiceUnavailable(
                f"MS6 returned HTTP {response.status_code}."
            )

        try:
            return response.json()
        except ValueError as exc:
            raise RatingsServiceUnavailable(
                "MS6 returned an invalid JSON response."
            ) from exc


def get_ms6_ratings_client() -> MS6RatingsClient:
    settings = get_settings()

    return MS6RatingsClient(
        url_template=settings.ms6_doctor_ratings_url_template,
        timeout_seconds=settings.ms6_timeout_seconds,
    )