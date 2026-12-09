import uuid
from datetime import date, timedelta

from sqlalchemy import select

from app.application.services.projections import EventEnvelope, apply_appointment_event
from app.infrastructure.persistence.models import OutboxModel
from tests.integration.conftest import (
    DEV_DOCTOR,
    INACTIVE_DOCTOR,
    OTHER_DOCTOR,
    PAU,
    bearer,
    next_weekday,
)

DOCTOR = bearer(DEV_DOCTOR, "DOCTOR")
STAFF = bearer(uuid.uuid4(), "STAFF")
ADMIN = bearer(uuid.uuid4(), "ADMIN")
PATIENT = bearer(uuid.uuid4(), "PATIENT")


def book(
    db, day: date, start: str, end: str, doctor=DEV_DOCTOR, version=1, action="booked"
) -> uuid.UUID:
    appointment = uuid.uuid4()
    with db() as s:
        apply_appointment_event(
            s,
            action,
            EventEnvelope.model_validate(
                {
                    "event_id": str(uuid.uuid4()),
                    "event_type": "AppointmentBooked",
                    "aggregate_id": str(appointment),
                    "aggregate_version": version,
                    "occurred_at": "2030-01-01T00:00:00Z",
                    "payload": {
                        "doctor_id": str(doctor),
                        "patient_id": str(uuid.uuid4()),
                        "appointment_date": day.isoformat(),
                        "start_time": start,
                        "end_time": end,
                    },
                }
            ),
        )
        s.commit()
    return appointment


# ------------------------------------------------------------------ public reads


def test_search_is_public_and_filters(client):
    everyone = client.get("/api/v1/doctors").json()
    assert len(everyone) == 7  # the inactive doctor is hidden
    assert {d["id"] for d in everyone} >= {str(DEV_DOCTOR), str(OTHER_DOCTOR)}
    first = next(d for d in everyone if d["id"] == str(DEV_DOCTOR))
    assert first["facilityName"] == "Clinique Pau Centre" and first["city"] == "Pau"
    assert first["price"] == 50.0 and first["rating"] == 4.8 and first["nextAvailable"]

    def ids(**q):
        return {d["lastName"] for d in client.get("/api/v1/doctors", params=q).json()}

    assert ids(specialty="cardiology") == {"Lefevre"}
    assert ids(city="bayonne") == {"Martin", "Moreau"}
    assert ids(maxPrice=30) == {"Benali"}
    assert ids(minRating=4.8) == {"Lefevre", "El Idrissi"}
    assert ids(query="tarbes") == {"Mansouri"}


def test_inactive_doctors_are_for_staff(client):
    assert (
        client.get("/api/v1/doctors", params={"includeInactive": True}).status_code
        == 403
    )
    assert (
        len(
            client.get(
                "/api/v1/doctors", params={"includeInactive": True}, headers=STAFF
            ).json()
        )
        == 8
    )
    assert client.get(f"/api/v1/doctors/{INACTIVE_DOCTOR}").status_code == 404


def test_cities_and_facilities(client):
    assert client.get("/api/v1/doctors/cities").json() == ["Bayonne", "Pau", "Tarbes"]
    facilities = client.get("/api/v1/facilities").json()
    assert len(facilities) == 4 and facilities[0]["city"] == "Bayonne"
    assert (
        client.get(f"/api/v1/facilities/{PAU}").json()["name"] == "Clinique Pau Centre"
    )
    assert (
        client.get(f"/api/v1/facilities/{uuid.uuid4()}").json()["code"]
        == "FACILITY_NOT_FOUND"
    )


def test_slots_show_bookings_and_skip_absences(client, db):
    monday = next_weekday(1)
    taken = book(db, monday, "09:30", "10:00")
    slots = client.get(
        f"/api/v1/doctors/{DEV_DOCTOR}/slots",
        params={"from": monday.isoformat(), "days": 3},
    ).json()
    monday_slots = [s for s in slots if s["start"].startswith(monday.isoformat())]
    assert len(monday_slots) == 16  # 09:00-17:00, 30 min
    assert [s["available"] for s in monday_slots[:3]] == [True, False, True]
    assert monday_slots[0]["start"].startswith(
        f"{monday.isoformat()}T09:00:00+0"
    )  # offset included
    assert taken

    r = client.post(
        f"/api/v1/doctors/{DEV_DOCTOR}/absences",
        headers=DOCTOR,
        json={
            "from": monday.isoformat(),
            "to": monday.isoformat(),
            "reason": "Conference",
        },
    )
    assert r.status_code == 201
    slots = client.get(
        f"/api/v1/doctors/{DEV_DOCTOR}/slots",
        params={"from": monday.isoformat(), "days": 1},
    ).json()
    assert slots == []


# ---------------------------------------------------------------- schedule rules


def test_working_hours_belong_to_the_doctor_or_staff(client):
    url = f"/api/v1/doctors/{DEV_DOCTOR}/working-hours"
    assert client.get(url).status_code == 401
    assert client.get(url, headers=bearer(OTHER_DOCTOR, "DOCTOR")).status_code == 403
    assert client.get(url, headers=PATIENT).status_code == 403
    week = client.get(url, headers=DOCTOR).json()
    assert [d["weekday"] for d in week] == [1, 2, 3, 4, 5, 6, 7]
    assert week[2] == {"weekday": 3, "enabled": True, "start": "09:00", "end": "12:00"}

    week[5] = {"weekday": 6, "enabled": True, "start": "10:00", "end": "13:00"}
    saved = client.put(url, headers=STAFF, json=week).json()
    assert saved[5]["enabled"] is True


def test_working_hours_change_is_refused_when_it_strands_a_booking(client, db):
    url = f"/api/v1/doctors/{DEV_DOCTOR}/working-hours"
    appointment = book(db, next_weekday(1), "16:00", "16:30")
    week = client.get(url, headers=DOCTOR).json()
    week[0]["end"] = "12:00"
    r = client.put(url, headers=DOCTOR, json=week)
    assert r.status_code == 409
    assert r.json()["code"] == "WORKING_HOURS_CONFLICT"
    assert r.json()["conflicting_appointments"] == [str(appointment)]

    week[0]["end"] = "16:30"  # still contains the booking
    assert client.put(url, headers=DOCTOR, json=week).status_code == 200


def test_invalid_working_hours(client):
    url = f"/api/v1/doctors/{DEV_DOCTOR}/working-hours"
    bad = [{"weekday": 1, "enabled": True, "start": "17:00", "end": "09:00"}]
    assert client.put(url, headers=DOCTOR, json=bad).status_code == 422
    twice = [{"weekday": 1, "enabled": True, "start": "09:00", "end": "12:00"}] * 2
    assert client.put(url, headers=DOCTOR, json=twice).status_code == 422


def test_absence_publishes_the_contract_event(client, db):
    start = date.today() + timedelta(days=10)
    r = client.post(
        f"/api/v1/doctors/{DEV_DOCTOR}/absences",
        headers={**DOCTOR, "X-Correlation-ID": "corr-1"},
        json={
            "from": start.isoformat(),
            "to": (start + timedelta(days=2)).isoformat(),
            "reason": "Medical conference",
        },
    )
    assert r.status_code == 201
    absence = r.json()
    with db() as s:
        row = s.scalars(select(OutboxModel)).one()
    env = row.envelope
    assert row.routing_key == "doctor.absence_recorded" and row.published_at is None
    assert (
        env["event_type"] == "DoctorAbsenceRecorded"
        and env["aggregate_id"] == absence["id"]
    )
    assert (
        env["correlation_id"] == "corr-1"
        and env["producer"] == "doctor-availability-service"
    )
    assert env["payload"] == {
        "absence_id": absence["id"],
        "doctor_id": str(DEV_DOCTOR),
        "from_date": absence["from"],
        "to_date": absence["to"],
        "reason": "Medical conference",
    }

    overlap = client.post(
        f"/api/v1/doctors/{DEV_DOCTOR}/absences",
        headers=DOCTOR,
        json={"from": absence["to"], "to": absence["to"], "reason": "x"},
    )
    assert overlap.json()["code"] == "ABSENCE_OVERLAP"
    past = client.post(
        f"/api/v1/doctors/{DEV_DOCTOR}/absences",
        headers=DOCTOR,
        json={"from": "2020-01-01", "to": "2020-01-02", "reason": "x"},
    )
    assert past.status_code == 422

    assert (
        len(client.get(f"/api/v1/doctors/{DEV_DOCTOR}/absences", headers=DOCTOR).json())
        == 1
    )
    url = f"/api/v1/doctors/{DEV_DOCTOR}/absences/{absence['id']}"
    assert client.delete(url, headers=bearer(OTHER_DOCTOR, "DOCTOR")).status_code == 403
    assert client.delete(url, headers=DOCTOR).status_code == 204
    assert client.delete(url, headers=DOCTOR).status_code == 404


def test_price(client):
    url = f"/api/v1/doctors/{DEV_DOCTOR}/price"
    assert client.put(url, headers=DOCTOR, json={"price": 65.5}).json() == {
        "price": 65.5,
        "currency": "EUR",
    }
    assert client.get(f"/api/v1/doctors/{DEV_DOCTOR}").json()["price"] == 65.5
    assert client.put(url, headers=DOCTOR, json={"price": -1}).status_code == 422
    assert (
        client.put(
            url, headers=bearer(OTHER_DOCTOR, "DOCTOR"), json={"price": 10}
        ).status_code
        == 403
    )


# -------------------------------------------------------------------- admin


def test_admin_creates_doctors_and_facilities(client):
    facility = client.post(
        "/api/v1/facilities",
        headers=ADMIN,
        json={
            "name": "Clinique Nord",
            "type": "CLINIC",
            "city": "Lille",
            "address": "1 rue X",
        },
    )
    assert facility.status_code == 201
    new = {
        "id": str(uuid.uuid4()),
        "firstName": "Ana",
        "lastName": "Diaz",
        "specialty": "neurology",
        "facilityId": facility.json()["id"],
        "price": 70,
        "languages": ["es"],
        "bio": "",
    }
    assert client.post("/api/v1/doctors", headers=STAFF, json=new).status_code == 403
    created = client.post("/api/v1/doctors", headers=ADMIN, json=new)
    assert created.status_code == 201 and created.json()["city"] == "Lille"
    assert (
        client.post("/api/v1/doctors", headers=ADMIN, json=new).json()["code"]
        == "DOCTOR_ALREADY_EXISTS"
    )


def test_patch_rights(client):
    url = f"/api/v1/doctors/{DEV_DOCTOR}"
    assert (
        client.patch(url, headers=DOCTOR, json={"bio": "New bio"}).json()["bio"]
        == "New bio"
    )
    assert client.patch(url, headers=DOCTOR, json={"active": False}).status_code == 403
    assert (
        client.patch(url, headers=ADMIN, json={"active": False}).json()["active"]
        is False
    )
    assert client.get(url).status_code == 404  # hidden from the public
    assert (
        client.get(url, headers=DOCTOR).json()["active"] is False
    )  # the doctor still sees it


# ----------------------------------------------------------------- internal


def test_slot_check_is_for_allowed_service_accounts(client):
    monday = next_weekday(1)
    url = f"/internal/v1/doctors/{DEV_DOCTOR}/slot-check"
    params = {"date": monday.isoformat(), "start": "09:30"}
    service = bearer(uuid.uuid4(), "", "appointment-service")
    assert client.get(url, params=params).status_code == 401
    assert client.get(url, params=params, headers=ADMIN).status_code == 401
    assert (
        client.get(
            url, params=params, headers=bearer(uuid.uuid4(), "", "other-service")
        ).status_code
        == 401
    )

    ok = client.get(url, params=params, headers=service).json()
    assert ok == {
        "doctor_id": str(DEV_DOCTOR),
        "appointment_date": monday.isoformat(),
        "start_time": "09:30",
        "end_time": "10:00",
        "bookable": True,
        "reason": None,
        "facility_id": str(PAU),
        "price": 50.0,
        "currency": "EUR",
        "doctor_first_name": "Daniel",
        "doctor_last_name": "Lefevre",
        "specialty": "cardiology",
        "facility_name": "Clinique Pau Centre",
    }
    sunday = client.get(
        url,
        params={"date": next_weekday(7).isoformat(), "start": "09:30"},
        headers=service,
    ).json()
    assert (sunday["bookable"], sunday["reason"]) == (False, "OUTSIDE_WORKING_HOURS")
    assert (
        client.get(
            f"/internal/v1/doctors/{uuid.uuid4()}/slot-check",
            params=params,
            headers=service,
        ).status_code
        == 404
    )


def test_problem_details_and_bad_tokens(client):
    r = client.get(
        f"/api/v1/doctors/{DEV_DOCTOR}/working-hours",
        headers={"Authorization": "Bearer bad"},
    )
    assert (
        r.status_code == 401 and r.headers["content-type"] == "application/problem+json"
    )
    assert r.json()["code"] == "UNAUTHENTICATED"
