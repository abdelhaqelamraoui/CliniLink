from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True, slots=True)
class DoctorAbsenceRecorded:
    """Domain event raised when a doctor absence is recorded."""

    doctor_id: UUID
    absence_id: UUID
    start_date: datetime
    end_date: datetime
    reason: str

    def __post_init__(self) -> None:
        if self.start_date >= self.end_date:
            raise ValueError("end_date must be after start_date")
