import json
import uuid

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
    assert client.get(url, headers=bearer(OTHER, "STAFF")).status_code == 200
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
