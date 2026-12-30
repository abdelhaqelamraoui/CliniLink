from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.domain.entities.doctor import Doctor
from app.domain.value_objects.doctor_search_criteria import DoctorSearchCriteria
from app.domain.value_objects.money import Money
from app.infrastructure.persistence.base import Base
from app.infrastructure.persistence.doctor_repository import (
    SqlAlchemyDoctorRepository,
)


@pytest.fixture
def session():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db_session:
        yield db_session

    Base.metadata.drop_all(engine)
    engine.dispose()


def make_doctor(
    name: str = "Test Doctor",
    specialty: str = "General Medicine",
    price: str = "50.00",
    rating: float = 4.0,
    rating_count: int = 10,
) -> Doctor:
    return Doctor(
        id=uuid4(),
        user_id=uuid4(),
        facility_id=uuid4(),
        name=name,
        specialty=specialty,
        consultation_price=Money(amount=Decimal(price)),
        average_rating=rating,
        rating_count=rating_count,
    )


def make_criteria(
    name: str = "",
    specialty: str = "",
    min_price: str = "0.00",
    max_price: str = "500.00",
    min_rating: float = 0.0,
    location: str | None = None,
) -> DoctorSearchCriteria:
    return DoctorSearchCriteria(
        name=name,
        specialty=specialty,
        min_price=Money(amount=Decimal(min_price)),
        max_price=Money(amount=Decimal(max_price)),
        min_rating=min_rating,
        location=location,
    )


def test_save_and_get_doctor(session):
    repository = SqlAlchemyDoctorRepository(session)
    doctor = make_doctor()

    repository.save(doctor)

    retrieved = repository.get_by_id(doctor.id)

    assert retrieved is not None
    assert retrieved.id == doctor.id
    assert retrieved.user_id == doctor.user_id
    assert retrieved.facility_id == doctor.facility_id
    assert retrieved.name == doctor.name
    assert retrieved.specialty == doctor.specialty
    assert retrieved.consultation_price == doctor.consultation_price
    assert retrieved.average_rating == doctor.average_rating
    assert retrieved.rating_count == doctor.rating_count


def test_get_by_id_returns_none_for_unknown_doctor(session):
    repository = SqlAlchemyDoctorRepository(session)

    assert repository.get_by_id(uuid4()) is None

def test_get_by_user_id_returns_matching_doctor(session):
    repository = SqlAlchemyDoctorRepository(session)
    doctor = make_doctor()

    repository.save(doctor)

    retrieved = repository.get_by_user_id(doctor.user_id)

    assert retrieved is not None
    assert retrieved.id == doctor.id
    assert retrieved.user_id == doctor.user_id


def test_get_by_user_id_returns_none_for_unknown_user(session):
    repository = SqlAlchemyDoctorRepository(session)

    assert repository.get_by_user_id(uuid4()) is None

def test_save_updates_existing_doctor(session):
    repository = SqlAlchemyDoctorRepository(session)
    doctor = make_doctor()

    repository.save(doctor)

    doctor.name = "Updated Doctor"
    doctor.consultation_price = Money(amount=Decimal("75.00"))
    doctor.average_rating = 4.8
    doctor.rating_count = 25

    repository.save(doctor)

    retrieved = repository.get_by_id(doctor.id)

    assert retrieved is not None
    assert retrieved.name == "Updated Doctor"
    assert retrieved.consultation_price.amount == Decimal("75.00")
    assert retrieved.average_rating == 4.8
    assert retrieved.rating_count == 25


def test_search_filters_by_name_specialty_price_and_rating(session):
    repository = SqlAlchemyDoctorRepository(session)

    matching = make_doctor(
        name="Alice Martin",
        specialty="Cardiology",
        price="120.00",
        rating=4.7,
    )
    wrong_name = make_doctor(
        name="Bob Martin",
        specialty="Cardiology",
        price="120.00",
        rating=4.9,
    )
    wrong_specialty = make_doctor(
        name="Alice Bernard",
        specialty="Dermatology",
        price="120.00",
        rating=4.9,
    )
    too_expensive = make_doctor(
        name="Alice Durand",
        specialty="Cardiology",
        price="250.00",
        rating=4.9,
    )
    low_rating = make_doctor(
        name="Alice Petit",
        specialty="Cardiology",
        price="120.00",
        rating=3.0,
    )

    for doctor in (
        matching,
        wrong_name,
        wrong_specialty,
        too_expensive,
        low_rating,
    ):
        repository.save(doctor)

    results = repository.search(
        make_criteria(
            name="alice",
            specialty="cardio",
            min_price="100.00",
            max_price="150.00",
            min_rating=4.0,
        )
    )

    assert [doctor.id for doctor in results] == [matching.id]


def test_search_orders_by_rating_then_name(session):
    repository = SqlAlchemyDoctorRepository(session)

    lower_rating = make_doctor(name="Zoe", rating=4.2)
    same_rating_z = make_doctor(name="Zoe", rating=4.8)
    same_rating_a = make_doctor(name="Alice", rating=4.8)

    for doctor in (lower_rating, same_rating_z, same_rating_a):
        repository.save(doctor)

    results = repository.search(make_criteria())

    assert [doctor.id for doctor in results] == [
        same_rating_a.id,
        same_rating_z.id,
        lower_rating.id,
    ]


def test_search_rejects_location_until_facility_location_is_available(session):
    repository = SqlAlchemyDoctorRepository(session)

    with pytest.raises(
        NotImplementedError,
        match="Location-based search requires facility location data",
    ):
        repository.search(make_criteria(location="Paris"))


def test_search_paginated_returns_correct_pages(session):
    repository = SqlAlchemyDoctorRepository(session)

    doctors = [
        make_doctor(name="Alice", rating=4.9),
        make_doctor(name="Bob", rating=4.8),
        make_doctor(name="Charlie", rating=4.7),
        make_doctor(name="David", rating=4.6),
    ]

    for doctor in doctors:
        repository.save(doctor)

    first_page, total_records = repository.search_paginated(
        make_criteria(),
        page=1,
        limit=2,
    )
    second_page, second_total = repository.search_paginated(
        make_criteria(),
        page=2,
        limit=2,
    )

    assert [doctor.id for doctor in first_page] == [
        doctors[0].id,
        doctors[1].id,
    ]
    assert [doctor.id for doctor in second_page] == [
        doctors[2].id,
        doctors[3].id,
    ]
    assert total_records == 4
    assert second_total == 4


def test_search_paginated_returns_empty_page_beyond_results(session):
    repository = SqlAlchemyDoctorRepository(session)

    for name in ("Alice", "Bob", "Charlie"):
        repository.save(make_doctor(name=name))

    results, total_records = repository.search_paginated(
        make_criteria(),
        page=3,
        limit=2,
    )

    assert results == []
    assert total_records == 3


def test_search_paginated_counts_filtered_results(session):
    repository = SqlAlchemyDoctorRepository(session)

    doctors = [
        make_doctor(name="Alice Martin", specialty="Cardiology", rating=4.9),
        make_doctor(name="Alice Bernard", specialty="Cardiology", rating=4.8),
        make_doctor(name="Alice Petit", specialty="Cardiology", rating=4.7),
        make_doctor(name="Bob Martin", specialty="Cardiology", rating=4.9),
        make_doctor(name="Alice Durand", specialty="Dermatology", rating=4.9),
    ]

    for doctor in doctors:
        repository.save(doctor)

    results, total_records = repository.search_paginated(
        make_criteria(name="Alice", specialty="Cardiology"),
        page=1,
        limit=2,
    )

    assert [doctor.id for doctor in results] == [
        doctors[0].id,
        doctors[1].id,
    ]
    assert total_records == 3
