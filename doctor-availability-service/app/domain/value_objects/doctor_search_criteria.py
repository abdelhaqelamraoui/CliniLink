from dataclasses import dataclass

from app.domain.value_objects.money import Money


@dataclass(frozen=True, slots=True)
class DoctorSearchCriteria:
    """Doctor search criteria based on Figure 3.2."""

    name: str
    specialty: str
    location: str
    min_price: Money
    max_price: Money
    min_rating: float
