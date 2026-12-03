from dataclasses import dataclass

from app.domain.value_objects.money import Money


@dataclass(frozen=True, slots=True)
class AvailabilityResult:
    """Result of checking a doctor's availability through MS2."""

    is_available: bool
    consultation_price: Money | None

    def __post_init__(self) -> None:
        if self.is_available and self.consultation_price is None:
            raise ValueError(
                "Consultation price is required when the doctor is available"
            )