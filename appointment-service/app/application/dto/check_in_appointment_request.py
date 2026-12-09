
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True, slots=True)
class CheckInAppointmentRequest:
    """Input data required to check in an appointment."""

    appointment_id: UUID
    checked_in_at: datetime
