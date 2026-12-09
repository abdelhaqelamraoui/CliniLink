from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True, slots=True)
class RescheduleAppointmentRequest:
    """Input data required to reschedule an appointment."""

    appointment_id: UUID
    new_start_at: datetime
    new_end_at: datetime