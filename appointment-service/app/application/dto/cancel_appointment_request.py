from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class CancelAppointmentRequest:
    """Input data required to cancel an appointment."""

    appointment_id: UUID
    cancellation_reason: str
    cancelled_by: UUID