"""appointment-service over REST, directly on the Docker network (not through the
gateway), with this service's Keycloak service account (client-credentials grant)."""

import logging
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import date

import httpx

from app.config import Settings
from app.errors import UnavailableError

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class AppointmentInfo:
    id: uuid.UUID
    patient_id: uuid.UUID
    doctor_id: uuid.UUID
    status: str
    appointment_date: date
    patient_name: str = ""
    doctor_name: str = ""
    specialty: str = ""
    facility_name: str = ""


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
            if self._token and self._expires > time.monotonic():
                return self._token
            if not self.s.keycloak_client_secret:
                raise UnavailableError("RECORDS_KC_CLIENT_SECRET is not set")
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
                raise UnavailableError("Keycloak unavailable") from e
            body = r.json()
            self._token = body["access_token"]
            self._expires = time.monotonic() + max(int(body.get("expires_in", 60)) - 30, 5)
            return self._token

    def forget(self) -> None:
        with self._lock:
            self._token = None


class AppointmentClient:
    def __init__(self, settings: Settings, http: httpx.Client | None = None) -> None:
        self.s = settings
        self.http = http or httpx.Client(timeout=settings.http_timeout_seconds)
        self.token = ServiceToken(settings, self.http)

    def get(self, appointment_id: uuid.UUID) -> AppointmentInfo | None:
        url = f"{self.s.appointment_url}/internal/v1/appointments/{appointment_id}"
        for attempt in (1, 2):
            try:
                r = self.http.get(url, headers={"Authorization": f"Bearer {self.token.get()}"})
            except httpx.HTTPError as e:
                log.warning("appointment lookup failed: %s", e)
                raise UnavailableError("Appointments cannot be checked right now.") from e
            if r.status_code == 401 and attempt == 1:  # token expired early
                self.token.forget()
                continue
            break
        if r.status_code == 404:
            return None
        if r.status_code != 200:
            log.warning("appointment lookup answered %s: %s", r.status_code, r.text[:300])
            raise UnavailableError("Appointments cannot be checked right now.")
        b = r.json()
        return AppointmentInfo(
            id=uuid.UUID(b["id"]),
            patient_id=uuid.UUID(b["patient_id"]),
            doctor_id=uuid.UUID(b["doctor_id"]),
            status=b["status"],
            appointment_date=date.fromisoformat(b["appointment_date"]),
            patient_name=b.get("patient_name", ""),
            doctor_name=b.get("doctor_name", ""),
            specialty=b.get("specialty", ""),
            facility_name=b.get("facility_name", ""),
        )
