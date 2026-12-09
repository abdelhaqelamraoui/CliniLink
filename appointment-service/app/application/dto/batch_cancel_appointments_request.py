from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class BatchCancelAppointmentsRequest:
    """Input data required for an availability-change cancellation batch."""

    operation_id: UUID
    doctor_id: UUID
    appointment_ids: tuple[UUID, ...]
    cancellation_reason: str

    def __post_init__(self) -> None:
        if not isinstance(self.operation_id, UUID):
            raise TypeError("Operation ID must be a UUID")

        if not isinstance(self.doctor_id, UUID):
            raise TypeError("Doctor ID must be a UUID")

        appointment_ids = tuple(self.appointment_ids)
        object.__setattr__(self, "appointment_ids", appointment_ids)

        if not appointment_ids:
            raise ValueError("At least one appointment ID is required")

        if not all(
            isinstance(appointment_id, UUID)
            for appointment_id in appointment_ids
        ):
            raise TypeError("All appointment IDs must be UUID instances")

        if len(set(appointment_ids)) != len(appointment_ids):
            raise ValueError("Appointment IDs must be unique")

        if (
            not isinstance(self.cancellation_reason, str)
            or not self.cancellation_reason.strip()
        ):
            raise ValueError("Cancellation reason must not be empty")