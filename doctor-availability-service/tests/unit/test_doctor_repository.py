from decimal import Decimal
from uuid import uuid4

import pytest

from app.application.ports.doctor_repository import DoctorRepository
from app.domain.entities.doctor import Doctor
from app.domain.value_objects.doctor_search_criteria import DoctorSearchCriteria
from app.domain.value_objects.money import Money


class FakeDoctorRepository(DoctorRepository):
    """In-memory test implementation of DoctorRepository."""

    def __init__(self) -> None:
        self.doctors: list[Doctor] = []

    def get_by_id(self, doctor_id):
        return next(
            (doctor for doctor in self.doctors if doctor.id == doctor_id),
            None,
        )

    def get_by_user_id(self, user_id):
        return next(
            (doctor for doctor in self.doctors if doctor.user_id == user_id),
            None,
        )

    def search(self, criteria):
        return self.doctors

    def save(self, doctor: Doctor) -> None:
        self.doctors.append(doctor)


def create_doctor() -> Doctor:
    return Doctor(
        id=uuid4(),
        user_id=uuid4(),
        facility_id=uuid4(),
        name="Dr. Test",
        specialty="Cardiology",
        consultation_price=Money(Decimal("60.00")),
        average_rating=4.5,
        rating_count=10,
    )


def test_doctor_repository_is_abstract() -> None:
    with pytest.raises(TypeError):
        DoctorRepository()


def test_doctor_repository_retrieves_saved_doctor() -> None:
    repository = FakeDoctorRepository()
    doctor = create_doctor()

    repository.save(doctor)

    assert repository.get_by_id(doctor.id) == doctor


def test_doctor_repository_returns_none_for_unknown_doctor() -> None:
    repository = FakeDoctorRepository()

    assert repository.get_by_id(uuid4()) is None


def test_doctor_repository_search_returns_doctors() -> None:
    repository = FakeDoctorRepository()
    doctor = create_doctor()
    repository.save(doctor)

    criteria = DoctorSearchCriteria(
        name="Dr. Test",
        specialty="Cardiology",
        location="Paris",
        min_price=Money(Decimal("30.00")),
        max_price=Money(Decimal("100.00")),
        min_rating=4.0,
    )

    assert repository.search(criteria) == [doctor]
