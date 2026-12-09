
from dataclasses import dataclass, field
from datetime import datetime
from typing import ClassVar
from uuid import UUID

from app.domain.enums.appointment_status import AppointmentStatus
from app.domain.exceptions.appointment_exceptions import (
    AppointmentCancellationError,
    AppointmentReschedulingError,
    InvalidAppointmentPriceError,
    InvalidAppointmentTimeError,
    InvalidAppointmentTransitionError,
)
from app.domain.value_objects.money import Money


@dataclass(slots=True)
class Appointment:
    id: UUID
    patient_id: UUID
    doctor_id: UUID
    facility_id: UUID
    start_at: datetime
    end_at: datetime
    price: Money | None

    checked_in_at: datetime | None = None
    cancellation_reason: str | None = None
    cancelled_by: UUID | None = None

    __status: AppointmentStatus = field(
        default=AppointmentStatus.REQUESTED,
        init=False,
        repr=False,
    )

    version: int = field(default=1, init=False)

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

    EXPIRATION_THRESHOLD: ClassVar[float] = 0.20

    def __post_init__(self) -> None:
        self._validate_time_range(self.start_at, self.end_at)

    @staticmethod
    def _validate_time_range(
        start_at: datetime,
        end_at: datetime,
    ) -> None:
        if (
            not isinstance(start_at, datetime)
            or not isinstance(end_at, datetime)
        ):
            raise InvalidAppointmentTimeError(
                "Appointment times must be datetime objects"
            )

        if (
            start_at.tzinfo is None
            or start_at.utcoffset() is None
            or end_at.tzinfo is None
            or end_at.utcoffset() is None
        ):
            raise InvalidAppointmentTimeError(
                "Appointment times must be timezone-aware"
            )

        if start_at >= end_at:
            raise InvalidAppointmentTimeError(
                "Appointment start time must be before end time"
            )

    def _validate_price_for_status(
        self,
        status: AppointmentStatus,
    ) -> None:
        if status == AppointmentStatus.RESERVED and self.price is None:
            raise InvalidAppointmentPriceError(
                "A reserved appointment must have a consultation price"
            )

    @classmethod
    def reconstitute(
        cls,
        *,
        id: UUID,
        patient_id: UUID,
        doctor_id: UUID,
        facility_id: UUID,
        start_at: datetime,
        end_at: datetime,
        price: Money | None,
        status: AppointmentStatus,
        version: int,
        checked_in_at: datetime | None = None,
        cancellation_reason: str | None = None,
        cancelled_by: UUID | None = None,
    ) -> "Appointment":
        """Restore an existing appointment from persisted data."""

        if not isinstance(status, AppointmentStatus):
            raise ValueError("Invalid persisted appointment status")

        if (
            not isinstance(version, int)
            or isinstance(version, bool)
            or version < 1
        ):
            raise ValueError("Appointment version must be a positive integer")

        appointment = cls(
            id=id,
            patient_id=patient_id,
            doctor_id=doctor_id,
            facility_id=facility_id,
            start_at=start_at,
            end_at=end_at,
            price=price,
            checked_in_at=checked_in_at,
            cancellation_reason=cancellation_reason,
            cancelled_by=cancelled_by,
        )

        appointment._validate_price_for_status(status)
        appointment.__status = status
        appointment.version = version

        return appointment

    @property
    def status(self) -> AppointmentStatus:
        """Expose the current status without allowing direct assignment."""

        return self.__status

    def transition_to(self, new_status: AppointmentStatus) -> None:
        """Change status only when the transition is allowed."""

        if new_status not in self._ALLOWED_TRANSITIONS[self.__status]:
            raise InvalidAppointmentTransitionError(
                f"Invalid appointment transition: "
                f"{self.__status.value} -> {new_status.value}"
            )

        self._validate_price_for_status(new_status)
        self.__status = new_status

    def check_in(self, checked_in_at: datetime) -> None:
        """Record check-in for a reserved appointment."""

        if self.__status != AppointmentStatus.RESERVED:
            raise InvalidAppointmentTransitionError(
                "Only reserved appointments can be checked in"
            )

        if self.checked_in_at is not None:
            raise InvalidAppointmentTransitionError(
                "Appointment has already been checked in"
            )

        if not isinstance(checked_in_at, datetime):
            raise InvalidAppointmentTimeError(
                "Check-in time must be a datetime object"
            )

        if (
            checked_in_at.tzinfo is None
            or checked_in_at.utcoffset() is None
        ):
            raise InvalidAppointmentTimeError(
                "Check-in time must be timezone-aware"
            )

        self.checked_in_at = checked_in_at
        self.version += 1

    def complete(self) -> None:
        """Complete a reserved appointment and increment its version."""

        self.transition_to(AppointmentStatus.COMPLETED)
        self.version += 1

    def cancel(
        self,
        reason: str,
        cancelled_by: UUID,
    ) -> None:
        """Cancel a reserved appointment and record who cancelled it."""

        if self.__status != AppointmentStatus.RESERVED:
            raise AppointmentCancellationError(
                "Only reserved appointments can be cancelled"
            )

        if not isinstance(reason, str) or not reason.strip():
            raise AppointmentCancellationError(
                "A cancellation reason is required"
            )

        if not isinstance(cancelled_by, UUID):
            raise AppointmentCancellationError(
                "A valid user ID is required for cancellation"
            )

        self.transition_to(AppointmentStatus.CANCELLED)

        self.cancellation_reason = reason.strip()
        self.cancelled_by = cancelled_by
        self.version += 1

    def cancel_automatically(self, reason: str) -> None:
        """Cancel a reserved appointment through an automated operation."""

        if self.__status != AppointmentStatus.RESERVED:
            raise AppointmentCancellationError(
                "Only reserved appointments can be cancelled automatically"
            )

        if not isinstance(reason, str) or not reason.strip():
            raise AppointmentCancellationError(
                "A cancellation reason is required"
            )

        self.transition_to(AppointmentStatus.CANCELLED)

        self.cancellation_reason = reason.strip()
        self.cancelled_by = None
        self.version += 1

    def reschedule(
        self,
        new_start_at: datetime,
        new_end_at: datetime,
    ) -> None:
        """Change the appointment time without changing its status."""

        if self.__status != AppointmentStatus.RESERVED:
            raise AppointmentReschedulingError(
                "Only reserved appointments can be rescheduled"
            )

        self._validate_time_range(new_start_at, new_end_at)

        if (
            self.start_at == new_start_at
            and self.end_at == new_end_at
        ):
            raise AppointmentReschedulingError(
                "The new appointment time must differ from the current time"
            )

        self.start_at = new_start_at
        self.end_at = new_end_at
        self.version += 1

    def expire_if_overdue(self, now: datetime) -> bool:
        """Expire a reserved appointment when lateness exceeds 20%."""

        if not isinstance(now, datetime):
            raise InvalidAppointmentTimeError(
                "Current time must be a datetime object"
            )

        if now.tzinfo is None or now.utcoffset() is None:
            raise InvalidAppointmentTimeError(
                "Current time must be timezone-aware"
            )

        if self.__status != AppointmentStatus.RESERVED:
            return False

        if self.checked_in_at is not None:
            return False

        duration = self.end_at - self.start_at
        allowed_lateness = duration * self.EXPIRATION_THRESHOLD
        expiration_time = self.start_at + allowed_lateness

        if now <= expiration_time:
            return False

        self.transition_to(AppointmentStatus.EXPIRED)
        self.version += 1

        return True
