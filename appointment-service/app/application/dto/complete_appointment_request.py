from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class CompleteAppointmentRequest:
    """Input data required to complete an appointment."""

    appointment_id: UUID