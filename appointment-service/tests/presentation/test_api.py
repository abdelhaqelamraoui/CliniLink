from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.presentation.api import auth
from app.presentation.dependencies.availability_service import get_availability_service
from app.presentation.dependencies.use_cases import get_policy
from tests.conftest import DOCTOR, PATIENT, at


def fake_decode(token: str) -> dict:
    """Test tokens: "<user id>|<ROLE,ROLE>|<client id>"."""
    user, roles, client = (token.split("|") + ["", ""])[:3]
    if user == "bad":
        raise auth.UnauthenticatedError("invalid token")
    return {
        "sub": user,
        "realm_access": {"roles": [r for r in roles.split(",") if r]},
        "azp": client or "clinilink-web",
        "given_name": "Amine",
        "family_name": "Rahmani",
    }


def bearer(user, roles: str = "", client: str = "") -> dict:
    return {"Authorization": f"Bearer {user}|{roles}|{client}"}


PATIENT_H = bearer(PATIENT, "PATIENT")
DOCTOR_H = bearer(DOCTOR, "DOCTOR")
STAFF_H = bearer(uuid4(), "STAFF")
OTHER_H = bearer(uuid4(), "PATIENT")


@pytest.fixture
def client(db, availability, policy, monkeypatch):
    monkeypatch.setattr(auth, "decode", fake_decode)
    app.dependency_overrides[get_availability_service] = lambda: availability
    app.dependency_overrides[get_policy] = lambda: policy
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def book(client, start="2030-01-07T10:00:00+01:00", headers=PATIENT_H, key=None):
    h = {**headers, **({"Idempotency-Key": key} if key else {})}
    return client.post(
        "/api/v1/appointments",
        headers=h,
        json={"doctorId": str(DOCTOR), "start": start, "reason": "Check-up"},
    )


def test_booking_takes_the_patient_from_the_token(client):
    r = book(client)
    assert r.status_code == 201, r.text
    a = r.json()
    assert a["patientId"] == str(PATIENT) and a["patientName"] == "Amine Rahmani"
    assert (
        a["start"] == "2030-01-07T10:00:00+01:00"
        and a["end"] == "2030-01-07T10:30:00+01:00"
    )
    assert (a["status"], a["price"], a["doctorName"]) == (
        "CONFIRMED",
        50.0,
        "Dr Daniel Lefevre",
    )


def test_a_start_without_offset_is_clinic_time(client):
    assert (
        book(client, start="2030-01-07T10:00:00").json()["start"]
        == "2030-01-07T10:00:00+01:00"
    )


def test_only_patients_book_and_a_token_is_required(client):
    assert book(client, headers={}).status_code == 401
    assert book(client, headers=DOCTOR_H).json()["code"] == "FORBIDDEN"
    bad = client.post(
        "/api/v1/appointments", headers={"Authorization": "Bearer bad"}, json={}
    )
    assert bad.status_code in (401, 422)


def test_conflicts_are_problem_details(client):
    book(client)
    r = book(client, headers=OTHER_H)
    assert r.status_code == 409
    assert r.headers["content-type"] == "application/problem+json"
    assert r.json()["code"] == "SLOT_TAKEN"
    r = book(client, start="2030-01-07T18:00:00+01:00")
    assert (r.json()["code"], r.json()["reason"]) == (
        "SLOT_UNAVAILABLE",
        "OUTSIDE_WORKING_HOURS",
    )


def test_idempotent_retry_and_lookup_after_timeout(client):
    first = book(client, key="abc").json()
    assert book(client, key="abc").json()["id"] == first["id"]
    assert (
        client.get("/api/v1/appointments/requests/abc", headers=PATIENT_H).json()["id"]
        == first["id"]
    )
    assert (
        client.get("/api/v1/appointments/requests/abc", headers=OTHER_H).status_code
        == 404
    )


def test_lists_and_access(client):
    a = book(client).json()
    assert [
        x["id"] for x in client.get("/api/v1/appointments/me", headers=PATIENT_H).json()
    ] == [a["id"]]
    assert client.get("/api/v1/appointments/me", headers=OTHER_H).json() == []
    assert (
        client.get(f"/api/v1/appointments/{a['id']}", headers=OTHER_H).status_code
        == 404
    )
    assert (
        client.get(f"/api/v1/appointments/{a['id']}", headers=DOCTOR_H).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/v1/patients/{PATIENT}/appointments", headers=OTHER_H
        ).status_code
        == 403
    )
    assert (
        len(
            client.get(
                f"/api/v1/patients/{PATIENT}/appointments", headers=STAFF_H
            ).json()
        )
        == 1
    )
    agenda = client.get(
        f"/api/v1/doctors/{DOCTOR}/appointments?date=2030-01-07", headers=DOCTOR_H
    )
    assert [x["id"] for x in agenda.json()] == [a["id"]]
    assert (
        client.get(
            f"/api/v1/doctors/{DOCTOR}/appointments?date=2030-01-07", headers=PATIENT_H
        ).status_code
        == 403
    )


def test_cancel_reschedule_check_in_complete(client, clock):
    a = book(client).json()
    url = f"/api/v1/appointments/{a['id']}"
    moved = client.post(
        f"{url}/reschedule",
        headers=PATIENT_H,
        json={"start": "2030-01-07T11:00:00+01:00"},
    )
    assert moved.json()["start"] == "2030-01-07T11:00:00+01:00"
    assert client.post(f"{url}/check-in", headers=PATIENT_H).status_code == 403
    clock.now = at(10, 45)
    assert (
        client.post(f"{url}/check-in", headers=STAFF_H).json()["status"] == "CHECKED_IN"
    )
    assert (
        client.post(f"{url}/complete", headers=DOCTOR_H).json()["status"] == "COMPLETED"
    )
    r = client.post(f"{url}/cancel", headers=STAFF_H, json={"reason": "x"})
    assert (r.status_code, r.json()["code"]) == (409, "INVALID_STATUS")


def test_patient_cancel_with_and_without_body(client, clock):
    a = book(client).json()
    assert (
        client.post(f"/api/v1/appointments/{a['id']}/cancel", headers=PATIENT_H).json()[
            "status"
        ]
        == "CANCELLED"
    )
    b = book(client, start="2030-01-07T09:00:00+01:00").json()
    clock.now = at(7, 30)
    r = client.post(
        f"/api/v1/appointments/{b['id']}/cancel",
        headers=PATIENT_H,
        json={"reason": "late"},
    )
    assert r.json()["code"] == "NOTICE_TOO_SHORT"


def test_internal_read_is_for_allowed_service_accounts(client):
    a = book(client).json()
    url = f"/internal/v1/appointments/{a['id']}"
    assert client.get(url).status_code == 401
    assert client.get(url, headers=STAFF_H).status_code == 401
    assert (
        client.get(url, headers=bearer(uuid4(), "", "notification-service")).status_code
        == 401
    )
    r = client.get(url, headers=bearer(uuid4(), "", "feedback-service")).json()
    assert r == {
        "id": a["id"],
        "patient_id": str(PATIENT),
        "doctor_id": str(DOCTOR),
        "facility_id": a["facilityId"],
        "status": "CONFIRMED",
        "appointment_date": "2030-01-07",
        "start_time": "10:00",
        "end_time": "10:30",
        "patient_name": "Amine Rahmani",
        "doctor_name": "Dr Daniel Lefevre",
        "specialty": "cardiology",
        "facility_name": "Clinique Pau Centre",
    }
    missing = client.get(
        f"/internal/v1/appointments/{uuid4()}",
        headers=bearer(uuid4(), "", "medical-records-service"),
    )
    assert missing.status_code == 404


def test_health(client):
    assert client.get("/health/live").json() == {"status": "UP"}
    assert client.get("/health/ready").json()["database"] == "UP"


def test_daily_stats_count_bookings_and_cancellations_for_staff(client):
    kept = book(client, start="2030-01-07T10:00:00+01:00").json()
    gone = book(client, start="2030-01-07T11:00:00+01:00").json()
    book(client, start="2030-01-08T10:00:00+01:00")  # another day
    client.post(f"/api/v1/appointments/{gone['id']}/cancel", headers=STAFF_H, json={"reason": "x"})

    r = client.get("/api/v1/appointments/stats?date=2030-01-07", headers=STAFF_H)
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["date"], body["booked"], body["cancelled"]) == ("2030-01-07", 1, 1)
    assert body["byStatus"]["CONFIRMED"] == 1 and kept["status"] == "CONFIRMED"
    assert (
        client.get("/api/v1/appointments/stats?date=2030-01-07", headers=PATIENT_H).status_code
        == 403
    )
