"""The client for feature/appointment-service: GET .../verify-completion?doctor_id= with
MS5_INTERNAL_TOKEN, answered like that branch does (``{"is_verified": bool}``)."""

import uuid
from datetime import UTC, date, datetime

import httpx
import pytest
from fastapi.testclient import TestClient

from app import auth
from app.config import Settings
from app.db import Base, SessionLocal, engine
from app.main import app
from app.models import CompletedVisitModel
from app.presentation.dependencies import appointment_service as dependency
from tests.conftest import bearer, fake_decode
from tests.factories import DOCTOR, OTHER, PATIENT

TOKEN = "t" * 32
VISIT = uuid.UUID("00000000-0000-4000-8000-0000000000bb")
URL = "/api/v1/reports"


class AppointmentServiceStub:
    """The route, credential check and answers of feature/appointment-service."""

    def __init__(self) -> None:
        self.completed = {VISIT: DOCTOR}
        self.token = TOKEN
        self.answer: httpx.Response | Exception | None = None
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if isinstance(self.answer, Exception):
            raise self.answer
        if self.answer:
            return self.answer
        if request.headers.get("authorization") != f"Bearer {self.token}":
            return httpx.Response(401, json={"detail": "Invalid internal service credentials."})
        *_, appointment_id, action = request.url.path.split("/")
        assert (request.method, action) == ("GET", "verify-completion")
        doctor = self.completed.get(uuid.UUID(appointment_id))
        verified = doctor is not None and str(doctor) == request.url.params["doctor_id"]
        return httpx.Response(200, json={"is_verified": verified})


@pytest.fixture
def ms3() -> AppointmentServiceStub:
    return AppointmentServiceStub()


@pytest.fixture
def client(ms3, monkeypatch):
    """The whole service, with only the HTTP transport simulated."""
    settings = Settings(appointment_url="http://ms3.test", ms5_internal_token=TOKEN)
    http = httpx.Client(transport=httpx.MockTransport(ms3))
    monkeypatch.setattr(dependency, "get_settings", lambda: settings)
    monkeypatch.setattr(dependency, "_http", lambda: http)
    monkeypatch.setattr(auth, "decode", fake_decode)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(engine)


def record_event(appointment_id=VISIT, doctor=DOCTOR) -> None:
    with SessionLocal() as session:
        session.add(
            CompletedVisitModel(
                appointment_id=appointment_id,
                patient_id=PATIENT,
                doctor_id=doctor,
                visit_date=date(2030, 1, 7),
                completed_at=datetime(2030, 1, 7, 10, 31, tzinfo=UTC),
            )
        )
        session.commit()


def write(client, appointment_id=VISIT, doctor=DOCTOR):
    body = {"appointmentId": str(appointment_id), "diagnosis": "Mild hypertension"}
    return client.post(URL, json=body, headers=bearer(doctor, "DOCTOR"))


def test_a_verified_visit_gets_its_report(client, ms3):
    record_event()
    r = write(client)
    assert r.status_code == 201
    report = r.json()
    assert (report["patientId"], report["doctorId"]) == (str(PATIENT), str(DOCTOR))
    # Not provided by that version of appointment-service.
    assert report["patientName"] == report["doctorName"] == ""
    assert report["specialty"] == report["facilityName"] == ""
    (request,) = ms3.requests
    assert request.url.path == f"/internal/v1/appointments/{VISIT}/verify-completion"
    assert dict(request.url.params) == {"doctor_id": str(DOCTOR)}
    assert request.headers["authorization"] == f"Bearer {TOKEN}"
    (mine,) = client.get(f"{URL}/me", headers=bearer(PATIENT)).json()
    assert mine["id"] == report["id"]


def test_wrong_doctor_and_not_completed_look_the_same(client, ms3):
    record_event()
    answers = [write(client, doctor=OTHER), write(client, uuid.uuid4())]
    ms3.completed.clear()  # no longer COMPLETED there: the event alone is not enough
    answers.append(write(client))
    for r in answers:
        assert (r.status_code, r.json()["code"]) == (409, "NOT_COMPLETED")
    assert len({r.json()["detail"] for r in answers}) == 1


def test_a_visit_whose_event_has_not_arrived_can_be_retried(client):
    assert write(client).status_code == 503
    record_event()
    assert write(client).status_code == 201


def test_an_event_for_another_doctor_is_refused(client):
    record_event(doctor=OTHER)
    assert write(client).status_code == 404


@pytest.mark.parametrize(
    "answer",
    [
        pytest.param(httpx.Response(401, json={"detail": "no"}), id="wrong token"),
        pytest.param(httpx.Response(404, json={"detail": "Not Found"}), id="route missing"),
        pytest.param(httpx.Response(503, json={"detail": "no"}), id="token not configured"),
        pytest.param(httpx.Response(500), id="server error"),
        pytest.param(httpx.Response(200, json={}), id="no result"),
        pytest.param(httpx.Response(200, json=[]), id="not an object"),
        pytest.param(httpx.Response(200, text="<html>"), id="not json"),
        pytest.param(httpx.ConnectError("refused"), id="connection refused"),
        pytest.param(httpx.ReadTimeout("slow"), id="timeout"),
    ],
)
def test_without_an_answer_no_report_is_written(client, ms3, answer):
    record_event()
    ms3.answer = answer
    r = write(client)
    assert (r.status_code, r.json()["code"]) == (503, "SERVICE_UNAVAILABLE")
    ms3.answer = None
    assert client.get(f"{URL}/pending", headers=bearer(DOCTOR, "DOCTOR")).json()


def test_only_true_verifies(client, ms3):
    record_event()
    ms3.answer = httpx.Response(200, json={"is_verified": "false"})
    assert write(client).status_code == 409


@pytest.mark.parametrize("token", [None, ""])
def test_without_the_token_the_version_on_master_is_used(monkeypatch, token):
    settings = Settings(ms5_internal_token=token)
    monkeypatch.setattr(dependency, "get_settings", lambda: settings)
    dependency._appointment_client.cache_clear()
    service = dependency.get_appointment_service(uow=None)
    assert type(service).__name__ == "AppointmentClient"
    dependency._appointment_client.cache_clear()
