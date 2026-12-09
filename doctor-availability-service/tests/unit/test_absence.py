from datetime import date
from uuid import uuid4

import pytest

from app.domain.entities.absence import Absence
from app.domain.events.doctor_absence_recorded import DoctorAbsenceRecorded


def absence(start: date, end: date, reason: str = "Medical conference") -> Absence:
    return Absence(uuid4(), start, end, reason)


def test_a_one_day_absence_is_allowed_and_covers_its_day():
    a = absence(date(2030, 1, 7), date(2030, 1, 7))
    assert a.covers(date(2030, 1, 7)) and not a.covers(date(2030, 1, 8))


def test_the_end_cannot_be_before_the_start():
    with pytest.raises(ValueError):
        absence(date(2030, 1, 8), date(2030, 1, 7))


@pytest.mark.parametrize("reason", ["", "   ", "x" * 256])
def test_a_reason_is_required(reason):
    with pytest.raises(ValueError):
        absence(date(2030, 1, 7), date(2030, 1, 8), reason)


def test_overlap_includes_shared_end_days():
    a = absence(date(2030, 1, 7), date(2030, 1, 10))
    assert a.overlaps(absence(date(2030, 1, 10), date(2030, 1, 12)))
    assert not a.overlaps(absence(date(2030, 1, 11), date(2030, 1, 12)))


def test_the_event_payload_follows_the_contract():
    doctor, absence_id = uuid4(), uuid4()
    event = DoctorAbsenceRecorded(
        doctor, absence_id, date(2030, 1, 7), date(2030, 1, 9), "Conference"
    )
    assert event.ROUTING_KEY == "doctor.absence_recorded"
    assert event.payload() == {
        "absence_id": str(absence_id),
        "doctor_id": str(doctor),
        "from_date": "2030-01-07",
        "to_date": "2030-01-09",
        "reason": "Conference",
    }
