from dataclasses import FrozenInstanceError
from decimal import Decimal

import pytest

from app.domain.value_objects.money import Money


def test_money_creation():
    price = Money(Decimal("50.00"), "EUR")

    assert price.amount == Decimal("50.00")
    assert price.currency == "EUR"


def test_money_is_immutable():
    price = Money(Decimal("50.00"), "EUR")

    with pytest.raises(FrozenInstanceError):
        price.amount = Decimal("60.00")


def test_money_rejects_negative_amount():
    with pytest.raises(ValueError):
        Money(Decimal("-10.00"), "EUR")


def test_money_rejects_invalid_currency():
    with pytest.raises(ValueError):
        Money(Decimal("10.00"), "eur")


def test_money_rejects_non_decimal_amount():
    with pytest.raises(TypeError):
        Money(50.00, "EUR")


def test_money_rejects_non_finite_amount():
    with pytest.raises(ValueError):
        Money(Decimal("NaN"), "EUR")
