from datetime import datetime
from uuid import uuid4

import pytest

from app.application.ports.absence_repository import AbsenceRepository
from app.domain.entities.absence import Absence


class FakeAbsenceRepository(AbsenceRepository):
    """In-memory test implementation of AbsenceRepository."""

    def __init__(self) -> None:
        self.absences: dict[tuple[object, object], Absence] = {}

    def get_by_id(self, doctor_id, absence_id):
        return self.absences.get((doctor_id, absence_id))

    def list_by_doctor(self, doctor_id):
        return [
            absence
            for (stored_doctor_id, _), absence in self.absences.items()
            if stored_doctor_id == doctor_id
        ]

    def save(self, doctor_id, absence):
        self.absences[(doctor_id, absence.id)] = absence

    def record_with_event(self, doctor_id, absence, event, correlation_id):
        self.save(doctor_id, absence)


def create_absence() -> Absence:
    return Absence(
        id=uuid4(),
        start_date=datetime(2026, 12, 10, 9, 0),
        end_date=datetime(2026, 12, 12, 17, 0),
        reason="Annual leave",
    )


def test_absence_repository_is_abstract() -> None:
    with pytest.raises(TypeError):
        AbsenceRepository()


def test_absence_repository_saves_and_retrieves_absence() -> None:
    repository = FakeAbsenceRepository()
    doctor_id = uuid4()
    absence = create_absence()

    repository.save(doctor_id, absence)

    assert repository.get_by_id(doctor_id, absence.id) == absence


def test_absence_repository_returns_none_for_unknown_absence() -> None:
    repository = FakeAbsenceRepository()

    assert repository.get_by_id(uuid4(), uuid4()) is None


def test_absence_repository_lists_absences_for_doctor() -> None:
    repository = FakeAbsenceRepository()
    doctor_id = uuid4()
    absence = create_absence()

    repository.save(doctor_id, absence)

    assert repository.list_by_doctor(doctor_id) == [absence]


def test_absence_repository_does_not_mix_doctors() -> None:
    repository = FakeAbsenceRepository()
    first_doctor_id = uuid4()
    second_doctor_id = uuid4()
    absence = create_absence()

    repository.save(first_doctor_id, absence)

    assert repository.list_by_doctor(second_doctor_id) == []
