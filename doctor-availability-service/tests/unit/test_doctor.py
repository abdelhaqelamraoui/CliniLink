from decimal import Decimal
from uuid import uuid4

import pytest

from app.domain.entities.doctor import Doctor, Specialty
from app.domain.value_objects.money import Money


def doctor(**overrides) -> Doctor:
    values = dict(
        id=uuid4(),
        first_name="Karim",
        last_name="Benali",
        specialty=Specialty.GENERAL,
        facility_id=uuid4(),
        consultation_price=Money(Decimal("25")),
    )
    return Doctor(**(values | overrides))


def test_a_doctor_has_defaults_for_rating_and_profile():
    d = doctor()
    assert (d.average_rating, d.rating_count, d.languages, d.bio, d.active) == (
        Decimal("0"),
        0,
        [],
        "",
        True,
    )


@pytest.mark.parametrize("field", ["first_name", "last_name"])
def test_names_are_required(field):
    with pytest.raises(ValueError):
        doctor(**{field: "  "})


def test_price_has_an_upper_bound():
    with pytest.raises(ValueError):
        doctor(consultation_price=Money(Decimal("10000.01")))
