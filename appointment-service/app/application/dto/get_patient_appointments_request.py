
from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class GetPatientAppointmentsRequest:
    """Input data required to retrieve a patient's appointments."""

    patient_id: UUID
