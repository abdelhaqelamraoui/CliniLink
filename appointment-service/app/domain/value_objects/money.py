from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Money:
    amount: Decimal
    currency: str

    def __post_init__(self):
        if not isinstance(self.amount, Decimal):
            raise TypeError("Amount must be a Decimal")

        if not self.amount.is_finite():
            raise ValueError("Amount must be finite")

        if self.amount < Decimal("0"):
            raise ValueError("Amount cannot be negative")

        if (
            not isinstance(self.currency, str)
            or len(self.currency) != 3
            or not self.currency.isalpha()
            or not self.currency.isupper()
        ):
            raise ValueError("Currency must be a 3-letter uppercase code")
