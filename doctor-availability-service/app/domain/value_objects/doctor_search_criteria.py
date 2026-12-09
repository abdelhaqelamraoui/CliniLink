from dataclasses import dataclass

from app.domain.value_objects.money import Money


@dataclass(frozen=True, slots=True)
class DoctorSearchCriteria:
    name: str
    specialty: str
    min_price: Money
    max_price: Money
    min_rating: float
    location: str | None = None
