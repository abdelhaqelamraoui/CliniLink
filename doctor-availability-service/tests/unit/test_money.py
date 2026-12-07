from decimal import Decimal

import pytest

from app.domain.value_objects.money import Money


def test_create_money_in_eur():
    money = Money(amount=Decimal("60.00"))

    assert money.amount == Decimal("60.00")
    assert money.currency == "EUR"


def test_create_money_with_zero_amount():
    money = Money(amount=Decimal("0.00"))

    assert money.amount == Decimal("0.00")


def test_reject_negative_amount():
    with pytest.raises(ValueError, match="cannot be negative"):
        Money(amount=Decimal("-10.00"))


def test_reject_float_amount():
    with pytest.raises(TypeError, match="must be a Decimal"):
        Money(amount=60.0)


def test_reject_non_finite_amount():
    with pytest.raises(ValueError, match="must be finite"):
        Money(amount=Decimal("NaN"))


def test_reject_non_eur_currency():
    with pytest.raises(ValueError, match="only EUR"):
        Money(amount=Decimal("60.00"), currency="USD")


def test_normalize_currency():
    money = Money(amount=Decimal("60.00"), currency="eur")

    assert money.currency == "EUR"


def test_money_is_immutable():
    money = Money(amount=Decimal("60.00"))

    with pytest.raises(AttributeError):
        money.amount = Decimal("80.00")
