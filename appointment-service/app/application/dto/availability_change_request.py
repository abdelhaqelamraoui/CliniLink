
from dataclasses import dataclass
from uuid import UUID

from app.application.dto.affected_period import AffectedPeriod


@dataclass(frozen=True, slots=True)
class AvailabilityChangeRequest:
    """Input data required to process a doctor's availability change."""

    operation_id: UUID
    doctor_id: UUID
    affected_periods: tuple[AffectedPeriod, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "affected_periods", tuple(self.affected_periods))

        if not self.affected_periods:
            raise ValueError("At least one affected period is required")

        if not all(
            isinstance(period, AffectedPeriod)
            for period in self.affected_periods
        ):
            raise TypeError("All affected periods must be AffectedPeriod instances")
