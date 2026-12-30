"""appointment-service over REST, directly on the Docker network (not through the gateway).

Its internal API exists in two versions: AppointmentClient speaks the one on master,
CompletionClient the one on feature/appointment-service."""

import logging
import threading
import time
import uuid
from datetime import date

import httpx

from app.application.exceptions.report_exceptions import UnavailableError
from app.application.interfaces.appointment_service import AppointmentService
from app.config import Settings
from app.domain.exceptions.report_exceptions import VisitNotCompletedError
from app.domain.repositories.completed_visit_repository import CompletedVisitRepository
from app.domain.value_objects.visit import COMPLETED, Visit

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


class AppointmentClient(AppointmentService):
    """GET /internal/v1/appointments/{id}, with this service's Keycloak service account."""

    def __init__(self, settings: Settings, http: httpx.Client | None = None) -> None:
        self.s = settings
        self.http = http or httpx.Client(timeout=settings.http_timeout_seconds)
        self.token = ServiceToken(settings, self.http)

    def get(self, appointment_id: uuid.UUID, doctor_id: uuid.UUID) -> Visit | None:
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
        return Visit(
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


class CompletionClient(AppointmentService):
    """GET /internal/v1/appointments/{id}/verify-completion?doctor_id=, with the shared
    MS5_INTERNAL_TOKEN.

    It answers only yes or no, so the patient and the date come from the visit's
    appointment.completed event. Neither carries the names, the specialty or the facility:
    they stay empty."""

    def __init__(
        self,
        settings: Settings,
        completed_visits: CompletedVisitRepository,
        http: httpx.Client,
    ) -> None:
        self.s = settings
        self.completed_visits = completed_visits
        self.http = http

    def get(self, appointment_id: uuid.UUID, doctor_id: uuid.UUID) -> Visit | None:
        if not self._is_verified(appointment_id, doctor_id):
            # Unknown, not completed and another doctor's visit all get the same answer.
            raise VisitNotCompletedError("This is not a completed visit of yours.")
        completed = self.completed_visits.get(appointment_id)
        if completed is None:
            log.warning("visit %s is verified but its event has not arrived", appointment_id)
            raise UnavailableError("The completed visit is still being recorded. Try again soon.")
        return Visit(
            id=completed.appointment_id,
            patient_id=completed.patient_id,
            doctor_id=completed.doctor_id,
            status=COMPLETED,
            appointment_date=completed.visit_date,
        )

    def _is_verified(self, appointment_id: uuid.UUID, doctor_id: uuid.UUID) -> bool:
        url = f"{self.s.appointment_url}/internal/v1/appointments/{appointment_id}"
        try:
            r = self.http.get(
                f"{url}/verify-completion",
                params={"doctor_id": str(doctor_id)},
                headers={"Authorization": f"Bearer {self.s.ms5_internal_token}"},
            )
            r.raise_for_status()
            verified = r.json()["is_verified"]
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
            log.warning("completion check failed: %r", e)
            raise UnavailableError("Appointments cannot be checked right now.") from e
        return verified is True
