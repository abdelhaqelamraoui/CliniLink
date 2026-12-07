from decimal import Decimal

from app.domain.value_objects.doctor_search_criteria import (
    DoctorSearchCriteria,
)
from app.domain.value_objects.money import Money


def test_create_doctor_search_criteria() -> None:
    criteria = DoctorSearchCriteria(
        name="John",
        specialty="Cardiology",
        location="Paris",
        min_price=Money(Decimal("40.00")),
        max_price=Money(Decimal("100.00")),
        min_rating=4.0,
    )

    assert criteria.name == "John"
    assert criteria.specialty == "Cardiology"
    assert criteria.location == "Paris"
    assert criteria.min_price == Money(Decimal("40.00"))
    assert criteria.max_price == Money(Decimal("100.00"))
    assert criteria.min_rating == 4.0
