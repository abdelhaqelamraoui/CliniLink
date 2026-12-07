from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class Money:
    """Immutable monetary value. CliniLink currently supports EUR only."""

    amount: Decimal
    currency: str = "EUR"

    def __post_init__(self) -> None:
        if not isinstance(self.amount, Decimal):
            raise TypeError("amount must be a Decimal")

        if not self.amount.is_finite():
            raise ValueError("amount must be finite")

        if self.amount < Decimal("0"):
            raise ValueError("amount cannot be negative")

        if not isinstance(self.currency, str):
            raise TypeError("currency must be a string")

        normalized_currency = self.currency.strip().upper()

        if normalized_currency != "EUR":
            raise ValueError("only EUR currency is supported")

        object.__setattr__(self, "currency", normalized_currency)
