from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True, slots=True)
class GetDoctorAppointmentConflictsRequest:
    """Input data required to check appointment conflicts for a doctor."""

    doctor_id: UUID
    start_at: datetime
    end_at: datetime

    def __post_init__(self) -> None:
        """Validate the requested time period."""

        if (
            self.start_at.tzinfo is None
            or self.start_at.utcoffset() is None
            or self.end_at.tzinfo is None
            or self.end_at.utcoffset() is None
        ):
            raise ValueError("Period datetimes must be timezone-aware")

        if self.start_at >= self.end_at:
            raise ValueError("Period start must be earlier than period end")