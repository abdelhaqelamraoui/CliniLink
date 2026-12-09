import json
import uuid
from datetime import date
from decimal import Decimal

from app.infrastructure.messaging.consumer import Outcome, process
from app.infrastructure.persistence.models import BookedSlotModel, DoctorModel
from tests.integration.conftest import DEV_DOCTOR

APPOINTMENT = uuid.uuid4()


def appointment_event(
    version: int, day="2030-01-07", start="09:00", end="09:30", event_id=None
) -> bytes:
    return json.dumps(
        {
            "event_id": str(event_id or uuid.uuid4()),
            "event_type": "x",
            "aggregate_id": str(APPOINTMENT),
            "aggregate_version": version,
            "occurred_at": "2030-01-01T00:00:00Z",
            "payload": {
                "doctor_id": str(DEV_DOCTOR),
                "patient_id": str(uuid.uuid4()),
                "appointment_date": day,
                "start_time": start,
                "end_time": end,
            },
        }
    ).encode()


def slot(db) -> BookedSlotModel:
    with db() as s:
        return s.get(BookedSlotModel, APPOINTMENT)


def doctor(db) -> DoctorModel:
    with db() as s:
        return s.get(DoctorModel, DEV_DOCTOR)


def test_booking_lifecycle(db):
    assert process(appointment_event(1), "appointment.booked") is Outcome.ACK
    assert (slot(db).status, slot(db).start_time.isoformat()) == ("BOOKED", "09:00:00")
    assert (
        process(
            appointment_event(2, start="10:00", end="10:30"), "appointment.rescheduled"
        )
        is Outcome.ACK
    )
    assert slot(db).start_time.isoformat() == "10:00:00"
    assert process(appointment_event(3), "appointment.checked_in") is Outcome.ACK
    assert process(appointment_event(4), "appointment.completed") is Outcome.ACK
    assert slot(db).status == "COMPLETED" and doctor(db).completed_visits == 1


def test_duplicates_and_older_versions_change_nothing(db):
    event_id = uuid.uuid4()
    assert (
        process(appointment_event(2, event_id=event_id), "appointment.cancelled")
        is Outcome.ACK
    )
    assert (
        process(appointment_event(2, event_id=event_id), "appointment.cancelled")
        is Outcome.IGNORED
    )
    assert (
        process(appointment_event(1), "appointment.booked") is Outcome.IGNORED
    )  # arrived late
    assert slot(db).status == "FREED"


def test_completion_counts_once(db):
    process(appointment_event(1), "appointment.booked")
    process(appointment_event(2), "appointment.completed")
    process(appointment_event(2), "appointment.completed")  # another copy, new event id
    assert doctor(db).completed_visits == 1


def test_bad_messages_are_rejected(db):
    assert process(b"not json", "appointment.booked") is Outcome.REJECT
    bad = json.loads(appointment_event(1))
    del bad["payload"]["start_time"]
    assert process(json.dumps(bad).encode(), "appointment.booked") is Outcome.REJECT
    assert process(appointment_event(1), "report.created") is Outcome.IGNORED


def rating(score: int, rating_id=None) -> bytes:
    rid = rating_id or uuid.uuid4()
    return json.dumps(
        {
            "event_id": str(uuid.uuid4()),
            "event_type": "DoctorRated",
            "aggregate_id": str(rid),
            "aggregate_version": 1,
            "occurred_at": "2030-01-01T00:00:00Z",
            "payload": {
                "rating_id": str(rid),
                "doctor_id": str(DEV_DOCTOR),
                "appointment_id": str(uuid.uuid4()),
                "score": score,
            },
        }
    ).encode()


def test_ratings_update_the_average_once(db):
    before = doctor(db)  # seeded: 4.80 over 126 ratings
    rid = uuid.uuid4()
    assert process(rating(1, rid), "doctor.rated") is Outcome.ACK
    assert (
        process(rating(1, rid), "doctor.rated") is Outcome.IGNORED
    )  # same rating, new event id
    after = doctor(db)
    assert after.rating_count == before.rating_count + 1
    assert after.average_rating == Decimal("4.77")
    assert process(rating(9), "doctor.rated") is Outcome.REJECT


def test_slot_dates_are_stored(db):
    process(appointment_event(1, day="2030-02-01"), "appointment.booked")
    assert slot(db).slot_date == date(2030, 2, 1)
