from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True, slots=True)
class CreateAppointmentRequest:
    """Input data required to request a new appointment."""

    patient_id: UUID
    doctor_id: UUID
    facility_id: UUID
    start_at: datetime
    end_at: datetime