from dataclasses import dataclass
from datetime import date
from uuid import UUID


@dataclass(frozen=True, slots=True)
class DoctorAbsenceRecorded:
    """Domain event raised when a doctor absence is recorded (routing key
    doctor.absence_recorded).

    The payload follows shared/events/schemas/doctor/
    doctor-absence-recorded.schema.json.
    """

    ROUTING_KEY = "doctor.absence_recorded"
    EVENT_TYPE = "DoctorAbsenceRecorded"

    doctor_id: UUID
    absence_id: UUID
    from_date: date
    to_date: date
    reason: str

    def __post_init__(self) -> None:
        if self.from_date > self.to_date:
            raise ValueError("the absence must end on or after its first day")

    def payload(self) -> dict:
        return {
            "absence_id": str(self.absence_id),
            "doctor_id": str(self.doctor_id),
            "from_date": self.from_date.isoformat(),
            "to_date": self.to_date.isoformat(),
            "reason": self.reason,
        }
