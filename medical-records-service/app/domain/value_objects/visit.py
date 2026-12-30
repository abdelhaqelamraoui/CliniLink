from dataclasses import dataclass
from datetime import date
from uuid import UUID

COMPLETED = "COMPLETED"


@dataclass(frozen=True, slots=True)
class Visit:
    """An appointment as appointment-service describes it. The names were copied there at
    booking."""

    id: UUID
    patient_id: UUID
    doctor_id: UUID
    status: str
    appointment_date: date
    patient_name: str = ""
    doctor_name: str = ""
    specialty: str = ""
    facility_name: str = ""

    @property
    def is_completed(self) -> bool:
        return self.status == COMPLETED
