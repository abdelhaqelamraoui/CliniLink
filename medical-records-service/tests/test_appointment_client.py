"""The client for the appointment-service on master, against a simulated Keycloak and
appointment-service.

These tests pin its contract: GET /internal/v1/appointments/{id} with a
client-credentials token."""

import uuid
from datetime import date

import httpx
import pytest

from app.application.exceptions.report_exceptions import UnavailableError
from app.appointments import AppointmentClient
from app.config import Settings
from tests.conftest import DOCTOR, PATIENT

APPOINTMENT = uuid.UUID("00000000-0000-4000-8000-0000000000aa")
BODY = {
    "id": str(APPOINTMENT),
    "patient_id": str(PATIENT),
    "doctor_id": str(DOCTOR),
    "facility_id": str(uuid.uuid4()),
    "status": "COMPLETED",
    "appointment_date": "2030-01-07",
    "start_time": "10:00",
    "end_time": "10:30",
    "patient_name": "Amine Rahmani",
    "doctor_name": "Dr Daniel Lefevre",
    "specialty": "cardiology",
    "facility_name": "Clinique Pau Centre",
}


class Backend:
    """Answers both services and records the requests."""

    def __init__(self) -> None:
        self.answers: list = []
        self.token_answer: httpx.Response | Exception | None = None
        self.token_requests: list[httpx.Request] = []
        self.lookups: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.host == "keycloak.test":
            self.token_requests.append(request)
            if isinstance(self.token_answer, Exception):
                raise self.token_answer
            name = f"token-{len(self.token_requests)}"
            return self.token_answer or httpx.Response(
                200, json={"access_token": name, "expires_in": 300}
            )
        self.lookups.append(request)
        answer = self.answers.pop(0) if self.answers else httpx.Response(200, json=BODY)
        if isinstance(answer, Exception):
            raise answer
        return answer


@pytest.fixture
def backend() -> Backend:
    return Backend()


@pytest.fixture
def client(backend) -> AppointmentClient:
    settings = Settings(
        appointment_url="http://appointments.test",
        keycloak_token_url="http://keycloak.test/token",
        RECORDS_KC_CLIENT_SECRET="secret",
    )
    return AppointmentClient(settings, httpx.Client(transport=httpx.MockTransport(backend)))


def test_the_visit_is_read_with_the_service_account(client, backend):
    visit = client.get(APPOINTMENT, DOCTOR)
    assert (visit.id, visit.patient_id, visit.doctor_id) == (APPOINTMENT, PATIENT, DOCTOR)
    assert (visit.status, visit.appointment_date) == ("COMPLETED", date(2030, 1, 7))
    assert (visit.patient_name, visit.doctor_name) == ("Amine Rahmani", "Dr Daniel Lefevre")
    assert (visit.specialty, visit.facility_name) == ("cardiology", "Clinique Pau Centre")
    (lookup,) = backend.lookups
    assert lookup.method == "GET"
    assert lookup.url.path == f"/internal/v1/appointments/{APPOINTMENT}"
    assert lookup.headers["authorization"] == "Bearer token-1"
    sent = backend.token_requests[0].content.decode()
    assert "grant_type=client_credentials" in sent
    assert "client_id=medical-records-service" in sent


def test_the_service_token_is_reused(client, backend):
    client.get(APPOINTMENT, DOCTOR)
    client.get(APPOINTMENT, DOCTOR)
    assert len(backend.token_requests) == 1


def test_an_expired_service_token_is_renewed_once(client, backend):
    backend.answers = [httpx.Response(401), httpx.Response(200, json=BODY)]
    assert client.get(APPOINTMENT, DOCTOR).status == "COMPLETED"
    assert [r.headers["authorization"] for r in backend.lookups] == [
        "Bearer token-1",
        "Bearer token-2",
    ]


def test_an_unknown_appointment_is_none(client, backend):
    backend.answers = [httpx.Response(404)]
    assert client.get(APPOINTMENT, DOCTOR) is None


@pytest.mark.parametrize(
    "answers",
    [
        pytest.param([httpx.Response(401), httpx.Response(401)], id="refused twice"),
        pytest.param([httpx.Response(403)], id="forbidden"),
        pytest.param([httpx.Response(500)], id="server error"),
        pytest.param([httpx.Response(503)], id="unavailable"),
        pytest.param([httpx.ConnectError("refused")], id="connection refused"),
        pytest.param([httpx.ReadTimeout("slow")], id="timeout"),
    ],
)
def test_a_failed_lookup_is_unavailable(client, backend, answers):
    backend.answers = list(answers)
    with pytest.raises(UnavailableError):
        client.get(APPOINTMENT, DOCTOR)


@pytest.mark.parametrize("answer", [httpx.Response(401), httpx.ConnectError("refused")])
def test_no_service_token_means_unavailable(client, backend, answer):
    backend.token_answer = answer
    with pytest.raises(UnavailableError):
        client.get(APPOINTMENT, DOCTOR)
    assert backend.lookups == []


def test_a_missing_client_secret_means_unavailable(backend):
    settings = Settings(RECORDS_KC_CLIENT_SECRET=None, appointment_url="http://appointments.test")
    http = httpx.Client(transport=httpx.MockTransport(backend))
    with pytest.raises(UnavailableError):
        AppointmentClient(settings, http).get(APPOINTMENT, DOCTOR)
