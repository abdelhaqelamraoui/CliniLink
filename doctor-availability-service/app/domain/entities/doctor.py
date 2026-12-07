from dataclasses import dataclass
from uuid import UUID

from app.domain.value_objects.money import Money


@dataclass(slots=True)
class Doctor:
    """Doctor entity based on Figure 3.2 of the Software Architecture Document."""

    id: UUID
    user_id: UUID
    facility_id: UUID
    name: str
    specialty: str
    consultation_price: Money
    average_rating: float
    rating_count: int
