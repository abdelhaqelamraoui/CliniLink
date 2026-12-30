import json
import uuid

import pytest
from sqlalchemy import select

from app.consumer import Outcome, process
from app.db import SessionLocal
from app.models import OutboxModel
from tests.conftest import DOCTOR, OTHER, PATIENT, bearer
from tests.contracts import validate

DOC = bearer(DOCTOR, "DOCTOR")


def write(client, appointment_id, headers=DOC, diagnosis="Mild hypertension"):
    return client.post(
        "/api/v1/reports",
        json={
            "appointmentId": str(appointment_id),
            "diagnosis": diagnosis,
            "prescription": "Amlodipine 5 mg",
            "notes": "Check again in 3 months",
        },
        headers=headers,
    )


def test_doctor_writes_the_report_and_report_created_is_queued(client, appointments):
    appt = appointments.add()
    r = write(client, appt)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["patientName"] == "Amine Rahmani" and body["doctorName"] == "Dr Daniel Lefevre"
    assert body["date"] == "2030-01-07" and body["specialty"] == "cardiology"

    with SessionLocal() as db:
        (row,) = db.scalars(select(OutboxModel)).all()
    assert row.routing_key == "report.created"
    validate(row.envelope, "report/report-created.schema.json")
    assert row.envelope["payload"] == {
        "report_id": body["id"],
        "appointment_id": str(appt),
        "patient_id": str(PATIENT),
        "doctor_id": str(DOCTOR),
    }


def test_one_report_per_visit_only_when_completed(client, appointments):
    appt = appointments.add()
    assert write(client, appt).status_code == 201
    assert write(client, appt).json()["code"] == "REPORT_EXISTS"
    r = write(client, appointments.add(status="CHECKED_IN"))
    assert r.status_code == 409 and r.json()["code"] == "NOT_COMPLETED"


def test_only_the_visits_doctor_writes(client, appointments):
    appt = appointments.add()
    assert write(client, appt, headers=bearer(PATIENT)).status_code == 403
    assert write(client, appt, headers=bearer(OTHER, "DOCTOR")).status_code == 404
    assert write(client, appt, diagnosis="   ").status_code == 422


def test_who_can_read(client, appointments):
    report = write(client, appointments.add()).json()
    url = f"/api/v1/reports/{report['id']}"
    assert client.get(url, headers=bearer(PATIENT)).status_code == 200
    assert client.get(url, headers=DOC).status_code == 200
    assert client.get(url, headers=bearer(OTHER)).status_code == 404
    assert client.get(url, headers=bearer(OTHER, "DOCTOR")).status_code == 404
    assert client.get(url).status_code == 401

    mine = client.get("/api/v1/reports/me", headers=bearer(PATIENT)).json()
    assert [x["id"] for x in mine] == [report["id"]]
    assert client.get("/api/v1/reports/me", headers=bearer(OTHER)).json() == []
    by_doctor = client.get(f"/api/v1/reports?doctorId={DOCTOR}", headers=DOC).json()
    assert len(by_doctor) == 1
    assert (
        client.get(
            f"/api/v1/reports?doctorId={DOCTOR}", headers=bearer(OTHER, "DOCTOR")
        ).status_code
        == 403
    )
    history = f"/api/v1/patients/{PATIENT}/reports"
    assert client.get(history, headers=bearer(PATIENT)).status_code == 200
    assert client.get(history, headers=bearer(OTHER)).status_code == 403


@pytest.mark.parametrize("role", ["STAFF", "ADMIN", "SUPER_ADMIN"])
def test_staff_and_admins_have_no_access(client, appointments, role):
    report = write(client, appointments.add()).json()
    # Even with an id that matches: the role itself gives nothing.
    for user in (OTHER, PATIENT, DOCTOR):
        headers = bearer(user, role)
        assert client.get(f"/api/v1/reports/{report['id']}", headers=headers).status_code == 404
        for path in (
            "/reports/me",
            "/reports/pending",
            f"/reports?doctorId={DOCTOR}",
            "/patients/me/reports",
            f"/patients/{PATIENT}/reports",
        ):
            assert client.get(f"/api/v1{path}", headers=headers).status_code == 403, path
        assert write(client, appointments.add(), headers=headers).status_code == 403


def test_a_staff_member_who_is_also_a_patient_reads_their_own_reports(client, appointments):
    report = write(client, appointments.add()).json()
    both = "STAFF,PATIENT"
    url = f"/api/v1/reports/{report['id']}"
    assert client.get(url, headers=bearer(PATIENT, both)).status_code == 200
    assert client.get(url, headers=bearer(OTHER, both)).status_code == 404


def test_a_doctor_does_not_read_the_patients_history(client, appointments):
    write(client, appointments.add())
    r = client.get(f"/api/v1/patients/{PATIENT}/reports", headers=DOC)
    assert r.status_code == 403


def test_the_documented_history_path_equals_the_frontends(client, appointments):
    write(client, appointments.add())
    write(client, appointments.add(patient=OTHER))
    mine = client.get("/api/v1/patients/me/reports", headers=bearer(PATIENT))
    assert mine.status_code == 200
    assert mine.json() == client.get("/api/v1/reports/me", headers=bearer(PATIENT)).json()
    assert [r["patientId"] for r in mine.json()] == [str(PATIENT)]
    assert client.get("/api/v1/patients/me/reports").status_code == 401
    assert client.get("/api/v1/patients/me/reports", headers=DOC).status_code == 403


def test_the_author_is_required_for_the_doctors_list(client):
    r = client.get("/api/v1/reports", headers=DOC)
    assert r.status_code == 400 and r.json()["code"] == "BAD_REQUEST"


def post(client, appointment_id, **fields):
    body = {"appointment_id": str(appointment_id), "diagnosis": "Mild hypertension", **fields}
    return client.post("/api/v1/reports", json=body, headers=DOC)


@pytest.mark.parametrize("flag", [True, False, None])
def test_follow_up_recommended_is_kept(client, appointments, flag):
    report = post(client, appointments.add(), follow_up_recommended=flag).json()
    assert report["followUpRecommended"] is flag
    url = f"/api/v1/reports/{report['id']}"
    assert client.get(url, headers=bearer(PATIENT)).json()["followUpRecommended"] is flag


def test_the_current_frontend_request_still_works(client, appointments):
    report = write(client, appointments.add()).json()
    assert report["followUpRecommended"] is None and report["doctorNotes"] is None
    assert report["notes"] == "Check again in 3 months"


@pytest.mark.parametrize("name", ["doctor_notes", "doctorNotes"])
def test_doctor_notes_are_shown_to_the_author_only(client, appointments, name):
    report = post(client, appointments.add(), **{name: "Suspected non-adherence"}).json()
    assert report["doctorNotes"] == "Suspected non-adherence"
    url = f"/api/v1/reports/{report['id']}"
    assert client.get(url, headers=DOC).json()["doctorNotes"] == "Suspected non-adherence"
    (listed,) = client.get(f"/api/v1/reports?doctorId={DOCTOR}", headers=DOC).json()
    assert listed["doctorNotes"] == "Suspected non-adherence"
    for path in (
        f"/reports/{report['id']}",
        "/reports/me",
        "/patients/me/reports",
        f"/patients/{PATIENT}/reports",
    ):
        r = client.get(f"/api/v1{path}", headers=bearer(PATIENT))
        assert r.status_code == 200 and "Suspected" not in r.text, path


@pytest.mark.parametrize(
    ("field", "value", "status"),
    [
        ("diagnosis", "x" * 4, 422),
        ("diagnosis", "x" * 5, 201),
        ("diagnosis", "  xxx  ", 422),
        ("diagnosis", "x" * 1000, 201),
        ("diagnosis", "x" * 1001, 422),
        ("prescription", "x" * 2000, 201),
        ("prescription", "x" * 2001, 422),
        ("doctor_notes", "x" * 3000, 201),
        ("doctor_notes", "x" * 3001, 422),
        ("notes", "x" * 10000, 201),
        ("notes", "x" * 10001, 422),
        ("follow_up_recommended", "yes", 422),
        ("follow_up_recommended", 1, 422),
    ],
)
def test_field_limits(client, appointments, field, value, status):
    r = post(client, appointments.add(), **{field: value})
    assert r.status_code == status
    if status == 422:
        assert r.json()["code"] == "VALIDATION_FAILED"


def completed_event(appointment_id: uuid.UUID, event_id: uuid.UUID | None = None) -> bytes:
    return json.dumps(
        {
            "event_id": str(event_id or uuid.uuid4()),
            "event_type": "AppointmentCompleted",
            "aggregate_id": str(appointment_id),
            "occurred_at": "2030-01-07T10:40:00Z",
            "payload": {
                "patient_id": str(PATIENT),
                "doctor_id": str(DOCTOR),
                "appointment_date": "2030-01-07",
            },
        }
    ).encode()


def test_completed_visits_feed_the_pending_list(client, appointments):
    appt = appointments.add()
    event = uuid.uuid4()
    assert process(completed_event(appt, event), "appointment.completed") == Outcome.ACK
    assert process(completed_event(appt, event), "appointment.completed") == Outcome.IGNORED
    assert process(b"{}", "appointment.completed") == Outcome.REJECT
    assert process(b"{}", "appointment.booked") == Outcome.IGNORED

    pending = client.get("/api/v1/reports/pending", headers=DOC).json()
    assert pending == [
        {"appointmentId": str(appt), "patientId": str(PATIENT), "date": "2030-01-07"}
    ]
    write(client, appt)
    assert client.get("/api/v1/reports/pending", headers=DOC).json() == []
    assert client.get("/api/v1/reports/pending", headers=bearer(PATIENT)).status_code == 403
