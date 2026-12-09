from sqlalchemy import select

from app.db import SessionLocal
from app.models import OutboxModel
from tests.conftest import DOCTOR, OTHER, PATIENT, bearer
from tests.contracts import validate


def rate(client, appointment_id, stars=5, user=PATIENT, roles="PATIENT", comment="Very kind"):
    return client.post(
        "/api/v1/ratings",
        json={"appointmentId": str(appointment_id), "stars": stars, "comment": comment},
        headers=bearer(user, roles),
    )


def test_patient_rates_a_completed_visit_and_doctor_rated_is_queued(client, appointments):
    appt = appointments.add()
    r = rate(client, appt)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["stars"] == 5 and body["doctorId"] == str(DOCTOR)
    assert body["visitDate"] == "2030-01-07"

    with SessionLocal() as db:
        (row,) = db.scalars(select(OutboxModel)).all()
    assert row.routing_key == "doctor.rated"
    validate(row.envelope, "doctor/doctor-rated.schema.json")
    assert row.envelope["payload"] == {
        "rating_id": body["id"],
        "doctor_id": str(DOCTOR),
        "appointment_id": str(appt),
        "score": 5,
    }


def test_only_once_per_visit(client, appointments):
    appt = appointments.add()
    assert rate(client, appt).status_code == 201
    r = rate(client, appt, stars=1)
    assert r.status_code == 409 and r.json()["code"] == "ALREADY_RATED"


def test_visit_must_be_completed(client, appointments):
    r = rate(client, appointments.add(status="CONFIRMED"))
    assert r.status_code == 409 and r.json()["code"] == "NOT_COMPLETED"


def test_someone_elses_or_unknown_visit_is_not_found(client, appointments):
    assert rate(client, appointments.add(patient=OTHER)).status_code == 404
    assert rate(client, DOCTOR).status_code == 404


def test_only_patients_rate_and_a_token_is_required(client, appointments):
    appt = appointments.add()
    assert rate(client, appt, user=DOCTOR, roles="DOCTOR").status_code == 403
    r = client.post("/api/v1/ratings", json={"appointmentId": str(appt), "stars": 5})
    assert r.status_code == 401


def test_stars_between_1_and_5(client, appointments):
    r = rate(client, appointments.add(), stars=6)
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_FAILED"


def test_my_ratings_and_public_doctor_ratings(client, appointments):
    rate(client, appointments.add(), stars=5)
    rate(client, appointments.add(), stars=2, comment="  ")
    mine = client.get("/api/v1/ratings/me", headers=bearer(PATIENT)).json()
    assert sorted(x["stars"] for x in mine) == [2, 5]
    assert client.get("/api/v1/ratings/me", headers=bearer(OTHER)).json() == []

    public = client.get(f"/api/v1/doctors/{DOCTOR}/ratings").json()
    assert public["count"] == 2 and public["average"] == 3.5
    assert {"stars": 2, "comment": None, "visitDate": "2030-01-07"} in public["items"]
    assert "patientId" not in public["items"][0]
