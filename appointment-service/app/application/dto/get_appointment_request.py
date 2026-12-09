from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class GetAppointmentRequest:
    """Input data required to retrieve an appointment."""

    appointment_id: UUID