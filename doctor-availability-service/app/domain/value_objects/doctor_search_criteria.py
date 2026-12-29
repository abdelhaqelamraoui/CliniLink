from dataclasses import dataclass

from app.domain.value_objects.money import Money


@dataclass(frozen=True, slots=True)
class DoctorSearchCriteria:
    name: str = ""
    specialty: str = ""
    min_price: Money | None = None
    max_price: Money | None = None
    min_rating: float | None = None
    location: str | None = None
