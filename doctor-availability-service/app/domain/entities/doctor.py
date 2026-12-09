from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from app.domain.value_objects.money import Money


class Specialty(StrEnum):
    GENERAL = "general"
    CARDIOLOGY = "cardiology"
    DERMATOLOGY = "dermatology"
    PEDIATRICS = "pediatrics"
    ORTHOPEDICS = "orthopedics"
    OPHTHALMOLOGY = "ophthalmology"
    GYNECOLOGY = "gynecology"
    NEUROLOGY = "neurology"


MAX_PRICE = Decimal("10000")


@dataclass(slots=True)
class Doctor:
    """Doctor profile (Figure 3.2). ``id`` is the doctor's account id in
    user-auth-service.
    """

    id: UUID
    first_name: str
    last_name: str
    specialty: Specialty
    facility_id: UUID
    consultation_price: Money
    average_rating: Decimal = Decimal("0")
    rating_count: int = 0
    languages: list[str] = field(default_factory=list)
    bio: str = ""
    active: bool = True

    def __post_init__(self) -> None:
        if not self.first_name.strip() or not self.last_name.strip():
            raise ValueError("first and last name are required")
        check_price(self.consultation_price)


def check_price(price: Money) -> None:
    if price.amount > MAX_PRICE:
        raise ValueError(f"price cannot exceed {MAX_PRICE} {price.currency}")
