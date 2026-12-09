from datetime import time
from uuid import uuid4

import pytest

from app.domain.entities.availability import Availability, DayOfWeek


def test_create_availability():
    availability_id = uuid4()

    availability = Availability(
        id=availability_id,
        day=DayOfWeek.MONDAY,
        start_time=time(9, 0),
        end_time=time(17, 0),
        slot_duration=30,
    )

    assert availability.id == availability_id
    assert availability.day == DayOfWeek.MONDAY
    assert availability.start_time == time(9, 0)
    assert availability.end_time == time(17, 0)
    assert availability.slot_duration == 30


def test_reject_end_time_before_start_time():
    with pytest.raises(ValueError, match="end_time must be after"):
        Availability(
            id=uuid4(),
            day=DayOfWeek.MONDAY,
            start_time=time(17, 0),
            end_time=time(9, 0),
            slot_duration=30,
        )


def test_reject_equal_start_and_end_times():
    with pytest.raises(ValueError, match="end_time must be after"):
        Availability(
            id=uuid4(),
            day=DayOfWeek.MONDAY,
            start_time=time(9, 0),
            end_time=time(9, 0),
            slot_duration=30,
        )


def test_reject_zero_slot_duration():
    with pytest.raises(ValueError, match="slot_duration must be positive"):
        Availability(
            id=uuid4(),
            day=DayOfWeek.MONDAY,
            start_time=time(9, 0),
            end_time=time(17, 0),
            slot_duration=0,
        )


def test_reject_negative_slot_duration():
    with pytest.raises(ValueError, match="slot_duration must be positive"):
        Availability(
            id=uuid4(),
            day=DayOfWeek.MONDAY,
            start_time=time(9, 0),
            end_time=time(17, 0),
            slot_duration=-30,
        )


def test_availability_is_immutable():
    availability = Availability(
        id=uuid4(),
        day=DayOfWeek.MONDAY,
        start_time=time(9, 0),
        end_time=time(17, 0),
        slot_duration=30,
    )

    with pytest.raises(AttributeError):
        availability.start_time = time(10, 0)
