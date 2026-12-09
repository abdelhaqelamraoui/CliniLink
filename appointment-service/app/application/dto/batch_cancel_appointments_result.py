from dataclasses import dataclass
from uuid import UUID

from app.domain.enums.appointment_status import AppointmentStatus


@dataclass(frozen=True, slots=True)
class UnchangedAppointment:
    """An appointment that was not cancelled, with its current status."""

    appointment_id: UUID
    current_status: AppointmentStatus


@dataclass(frozen=True, slots=True)
class BatchCancelAppointmentsResult:
    """Outcome of a batch-cancellation operation."""

    operation_id: UUID
    cancelled_appointment_ids: tuple[UUID, ...]
    unchanged_appointments: tuple[UnchangedAppointment, ...]

    def __post_init__(self) -> None:
        cancelled_ids = tuple(self.cancelled_appointment_ids)
        unchanged = tuple(self.unchanged_appointments)

        object.__setattr__(
            self,
            "cancelled_appointment_ids",
            cancelled_ids,
        )
        object.__setattr__(
            self,
            "unchanged_appointments",
            unchanged,
        )

        if not isinstance(self.operation_id, UUID):
            raise TypeError("Operation ID must be a UUID")

        if not all(
            isinstance(appointment_id, UUID)
            for appointment_id in cancelled_ids
        ):
            raise TypeError("Cancelled appointment IDs must be UUID instances")

        if len(set(cancelled_ids)) != len(cancelled_ids):
            raise ValueError("Cancelled appointment IDs must be unique")

        if not all(
            isinstance(item, UnchangedAppointment)
            for item in unchanged
        ):
            raise TypeError(
                "Unchanged appointments must be UnchangedAppointment instances"
            )

        unchanged_ids = {
            item.appointment_id for item in unchanged
        }

        if len(unchanged_ids) != len(unchanged):
            raise ValueError("Unchanged appointment IDs must be unique")

        if set(cancelled_ids) & unchanged_ids:
            raise ValueError(
                "An appointment cannot be both cancelled and unchanged"
            )