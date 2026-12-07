from decimal import Decimal
from uuid import uuid4

from app.domain.entities.doctor import Doctor
from app.domain.value_objects.money import Money


def test_create_doctor_with_uml_attributes():
    doctor_id = uuid4()
    user_id = uuid4()
    facility_id = uuid4()
    price = Money(amount=Decimal("60.00"))

    doctor = Doctor(
        id=doctor_id,
        user_id=user_id,
        facility_id=facility_id,
        name="Alex Martin",
        specialty="Cardiology",
        consultation_price=price,
        average_rating=4.5,
        rating_count=20,
    )

    assert doctor.id == doctor_id
    assert doctor.user_id == user_id
    assert doctor.facility_id == facility_id
    assert doctor.name == "Alex Martin"
    assert doctor.specialty == "Cardiology"
    assert doctor.consultation_price == price
    assert doctor.average_rating == 4.5
    assert doctor.rating_count == 20


def test_doctor_consultation_price_is_money():
    doctor = Doctor(
        id=uuid4(),
        user_id=uuid4(),
        facility_id=uuid4(),
        name="Alex Martin",
        specialty="Cardiology",
        consultation_price=Money(amount=Decimal("60.00")),
        average_rating=0.0,
        rating_count=0,
    )

    assert isinstance(doctor.consultation_price, Money)
    assert doctor.consultation_price.amount == Decimal("60.00")
    assert doctor.consultation_price.currency == "EUR"
