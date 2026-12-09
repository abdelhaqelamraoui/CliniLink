from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class VerifyAppointmentCompletionRequest:
    """Request to verify appointment completion and doctor ownership."""

    appointment_id: UUID
    doctor_id: UUID