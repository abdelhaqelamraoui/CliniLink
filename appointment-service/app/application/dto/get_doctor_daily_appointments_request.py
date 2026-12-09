from dataclasses import dataclass
from datetime import date
from uuid import UUID


@dataclass(frozen=True, slots=True)
class GetDoctorDailyAppointmentsRequest:
    """Input data required to retrieve a doctor's appointments for a day."""

    doctor_id: UUID
    appointment_date: date
    timezone_name: str