"""doctor-availability-service (MS2) over REST, directly on the Docker network (not
through the gateway), with this service's Keycloak service account
(client-credentials grant).
"""

import logging
import threading
import time as monotonic
from datetime import date, time
from decimal import Decimal
from uuid import UUID

import httpx

from app.application.dto.availability_result import AvailabilityResult
from app.application.exceptions.doctor_unavailable_error import (
    AvailabilityServiceUnavailableError,
)
from app.application.interfaces.availability_service import AvailabilityService
from app.config import Settings
from app.domain.value_objects.money import Money

log = logging.getLogger(__name__)


class ServiceToken:
    """A client-credentials access token, reused until 30 s before it expires."""

    def __init__(self, settings: Settings, http: httpx.Client) -> None:
        self.s = settings
        self.http = http
        self._token: str | None = None
        self._expires = 0.0
        self._lock = threading.Lock()

    def get(self) -> str:
        with self._lock:
            if self._token and self._expires > monotonic.monotonic():
                return self._token
            if not self.s.keycloak_client_secret:
                raise AvailabilityServiceUnavailableError(
                    "APPOINTMENT_KC_CLIENT_SECRET is not set"
                )
            try:
                r = self.http.post(
                    self.s.keycloak_token_url,
                    data={
                        "grant_type": "client_credentials",
                        "client_id": self.s.keycloak_client_id,
                        "client_secret": self.s.keycloak_client_secret,
                    },
                )
                r.raise_for_status()
            except httpx.HTTPError as e:
                log.warning("service token unavailable: %s", e)
                raise AvailabilityServiceUnavailableError("Keycloak unavailable") from e
            body = r.json()
            self._token = body["access_token"]
            self._expires = monotonic.monotonic() + max(
                int(body.get("expires_in", 60)) - 30, 5
            )
            return self._token

    def forget(self) -> None:
        with self._lock:
            self._token = None


class HttpAvailabilityService(AvailabilityService):
    def __init__(self, settings: Settings, http: httpx.Client | None = None) -> None:
        self.s = settings
        self.http = http or httpx.Client(timeout=settings.http_timeout_seconds)
        self.token = ServiceToken(settings, self.http)

    def check_availability(
        self, doctor_id: UUID, day: date, start: time
    ) -> AvailabilityResult:
        base = self.s.doctor_availability_url
        url = f"{base}/internal/v1/doctors/{doctor_id}/slot-check"
        params = {"date": day.isoformat(), "start": start.strftime("%H:%M")}
        for attempt in (1, 2):
            try:
                r = self.http.get(
                    url,
                    params=params,
                    headers={"Authorization": f"Bearer {self.token.get()}"},
                )
            except httpx.HTTPError as e:
                log.warning("slot check failed: %s", e)
                raise AvailabilityServiceUnavailableError(
                    "The doctor's schedule cannot be checked right now."
                ) from e
            if (
                r.status_code == 401 and attempt == 1
            ):  # token expired early: get a new one
                self.token.forget()
                continue
            break
        if r.status_code == 404:
            return AvailabilityResult(is_available=False, reason="DOCTOR_NOT_FOUND")
        if r.status_code != 200:
            log.warning("slot check answered %s: %s", r.status_code, r.text[:300])
            raise AvailabilityServiceUnavailableError(
                "The doctor's schedule cannot be checked right now."
            )
        body = r.json()
        if not body["bookable"]:
            return AvailabilityResult(is_available=False, reason=body.get("reason"))
        name = (
            f"Dr {body.get('doctor_first_name', '')} {body.get('doctor_last_name', '')}"
        )
        return AvailabilityResult(
            is_available=True,
            end_time=time.fromisoformat(body["end_time"]),
            facility_id=UUID(body["facility_id"]),
            consultation_price=Money(
                Decimal(str(body["price"])), body.get("currency", "EUR")
            ),
            doctor_name=name.strip(),
            specialty=body.get("specialty", ""),
            facility_name=body.get("facility_name", ""),
        )

    def close(self) -> None:
        self.http.close()
