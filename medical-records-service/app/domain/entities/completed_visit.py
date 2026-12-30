from dataclasses import dataclass
from datetime import date
from uuid import UUID


@dataclass(frozen=True, slots=True)
class CompletedVisit:
    """A completed consultation, known from appointment.completed, that may get a report."""

    appointment_id: UUID
    patient_id: UUID
    doctor_id: UUID
    visit_date: date
