from dataclasses import dataclass
from datetime import time
from uuid import UUID

from app.domain.value_objects.money import Money


@dataclass(frozen=True, slots=True)
class AvailabilityResult:
    """Answer of doctor-availability-service's slot check."""

    is_available: bool
    reason: str | None = None  # why not, when is_available is False
    end_time: time | None = None
    facility_id: UUID | None = None
    consultation_price: Money | None = None
    doctor_name: str = ""
    specialty: str = ""
    facility_name: str = ""
