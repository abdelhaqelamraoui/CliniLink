
from dataclasses import dataclass, field
from datetime import datetime
from typing import ClassVar
from uuid import UUID

from app.domain.enums.appointment_status import AppointmentStatus
from app.domain.value_objects.money import Money


@dataclass(slots=True)
class Appointment:
    id: UUID
    patient_id: UUID
    doctor_id: UUID
    facility_id: UUID
    slot_id: UUID
    price: Money

    checked_in_at: datetime | None = None
    cancellation_reason: str | None = None
    cancelled_by: UUID | None = None

    __status: AppointmentStatus = field(
        default=AppointmentStatus.REQUESTED,
        init=False,
        repr=False,
    )

    version: int = field(default=1, init=False)

    # Single source of truth for lifecycle transitions.
    _ALLOWED_TRANSITIONS: ClassVar[
        dict[AppointmentStatus, set[AppointmentStatus]]
    ] = {
        AppointmentStatus.REQUESTED: {
            AppointmentStatus.RESERVED,
            AppointmentStatus.REJECTED,
        },
        AppointmentStatus.RESERVED: {
            AppointmentStatus.CANCELLED,
            AppointmentStatus.COMPLETED,
            AppointmentStatus.EXPIRED,
        },
        AppointmentStatus.REJECTED: set(),
        AppointmentStatus.CANCELLED: set(),
        AppointmentStatus.COMPLETED: set(),
        AppointmentStatus.EXPIRED: set(),
    }

    @property
    def status(self) -> AppointmentStatus:
        """Expose the current status without allowing direct assignment."""
        return self.__status

    def transition_to(self, new_status: AppointmentStatus) -> None:
        """Change status only when the transition is allowed."""
        if new_status not in self._ALLOWED_TRANSITIONS[self.__status]:
            raise ValueError(
                f"Invalid appointment transition: "
                f"{self.__status.value} -> {new_status.value}"
            )

        self.__status = new_status

    def reschedule(self, new_slot_id: UUID) -> None:
        """Change the appointment slot without changing its status."""
        if self.__status != AppointmentStatus.RESERVED:
            raise ValueError(
                "Only reserved appointments can be rescheduled"
            )

        if self.slot_id == new_slot_id:
            raise ValueError(
                "The new slot must be different from the current slot"
            )

        self.slot_id = new_slot_id
        self.version += 1
