
from dataclasses import dataclass
from datetime import date
from uuid import UUID


@dataclass(frozen=True, slots=True)
class GetDoctorDailyAppointmentsRequest:
    """Input data required to retrieve a doctor's daily appointments."""

    doctor_id: UUID
    appointment_date: date
