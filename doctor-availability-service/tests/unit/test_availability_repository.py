from datetime import time
from uuid import uuid4

import pytest

from app.application.ports.availability_repository import AvailabilityRepository
from app.domain.entities.availability import Availability, DayOfWeek


class FakeAvailabilityRepository(AvailabilityRepository):
    """In-memory test implementation of AvailabilityRepository."""

    def __init__(self) -> None:
        self.rules: dict[tuple[object, object], Availability] = {}

    def get_by_id(self, doctor_id, availability_id):
        return self.rules.get((doctor_id, availability_id))

    def list_by_doctor(self, doctor_id):
        return [
            availability
            for (stored_doctor_id, _), availability in self.rules.items()
            if stored_doctor_id == doctor_id
        ]

    def save(self, doctor_id, availability):
        self.rules[(doctor_id, availability.id)] = availability


def create_availability() -> Availability:
    return Availability(
        id=uuid4(),
        day=DayOfWeek.MONDAY,
        start_time=time(9, 0),
        end_time=time(17, 0),
        slot_duration=30,
    )


def test_availability_repository_is_abstract() -> None:
    with pytest.raises(TypeError):
        AvailabilityRepository()


def test_availability_repository_saves_and_retrieves_rule() -> None:
    repository = FakeAvailabilityRepository()
    doctor_id = uuid4()
    availability = create_availability()

    repository.save(doctor_id, availability)

    assert repository.get_by_id(doctor_id, availability.id) == availability


def test_availability_repository_returns_none_for_unknown_rule() -> None:
    repository = FakeAvailabilityRepository()

    assert repository.get_by_id(uuid4(), uuid4()) is None


def test_availability_repository_lists_rules_for_doctor() -> None:
    repository = FakeAvailabilityRepository()
    doctor_id = uuid4()
    availability = create_availability()

    repository.save(doctor_id, availability)

    assert repository.list_by_doctor(doctor_id) == [availability]


def test_availability_repository_does_not_mix_doctors() -> None:
    repository = FakeAvailabilityRepository()
    first_doctor_id = uuid4()
    second_doctor_id = uuid4()
    availability = create_availability()

    repository.save(first_doctor_id, availability)

    assert repository.list_by_doctor(second_doctor_id) == []
