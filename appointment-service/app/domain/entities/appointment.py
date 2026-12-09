from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import ClassVar
from uuid import UUID

from app.domain.enums.appointment_status import AppointmentStatus
from app.domain.exceptions.appointment_exceptions import (
    AppointmentCancellationError,
    AppointmentCheckInError,
    AppointmentReschedulingError,
    InvalidAppointmentPriceError,
    InvalidAppointmentTimeError,
    InvalidAppointmentTransitionError,
    NoShowError,
)
from app.domain.value_objects.money import Money

S = AppointmentStatus


def _require_aware(*values: datetime) -> None:
    for value in values:
        if not isinstance(value, datetime):
            raise InvalidAppointmentTimeError(
                "Appointment times must be datetime objects"
            )
        if value.tzinfo is None or value.utcoffset() is None:
            raise InvalidAppointmentTimeError(
                "Appointment times must be timezone-aware"
            )


@dataclass(slots=True)
class Appointment:
    """A booked consultation. It is created CONFIRMED: the slot was checked with
    doctor-availability-service before.

    Every change increments ``version``; events carry it as ``aggregate_version`` so
    consumers can ignore older copies."""

    id: UUID
    patient_id: UUID
    doctor_id: UUID
    facility_id: UUID
    start_at: datetime
    end_at: datetime
    price: Money

    # Copies taken at booking time, shown in lists without asking other services.
    patient_name: str = ""
    doctor_name: str = ""
    specialty: str = ""
    facility_name: str = ""
    reason: str | None = None

    checked_in_at: datetime | None = None
    cancellation_reason: str | None = None
    cancelled_by: UUID | None = None
    absence_id: UUID | None = None

    __status: AppointmentStatus = field(default=S.CONFIRMED, init=False, repr=False)
    version: int = field(default=1, init=False)

    # A patient who has not arrived when 20% of the slot has passed loses the
    # appointment.
    LATE_THRESHOLD: ClassVar[float] = 0.2
    # Check-in opens this long before the start.
    CHECK_IN_OPENS: ClassVar[timedelta] = timedelta(hours=2)

    _ALLOWED_TRANSITIONS: ClassVar[dict[AppointmentStatus, set[AppointmentStatus]]] = {
        S.CONFIRMED: {
            S.CHECKED_IN,
            S.CANCELLED,
            S.AUTO_CANCELLED_LATE,
            S.CANCELLED_DOCTOR_ABSENT,
            S.NO_SHOW,
        },
        S.CHECKED_IN: {S.COMPLETED, S.CANCELLED, S.CANCELLED_DOCTOR_ABSENT, S.EXPIRED},
        S.COMPLETED: set(),
        S.CANCELLED: set(),
        S.AUTO_CANCELLED_LATE: set(),
        S.CANCELLED_DOCTOR_ABSENT: set(),
        S.NO_SHOW: set(),
        S.EXPIRED: set(),
    }

    def __post_init__(self) -> None:
        self._validate_time_range(self.start_at, self.end_at)
        if not isinstance(self.price, Money):
            raise InvalidAppointmentPriceError(
                "An appointment must have a consultation price"
            )

    @staticmethod
    def _validate_time_range(start_at: datetime, end_at: datetime) -> None:
        _require_aware(start_at, end_at)
        if start_at >= end_at:
            raise InvalidAppointmentTimeError(
                "Appointment start time must be before end time"
            )

    @classmethod
    def reconstitute(
        cls, *, status: AppointmentStatus, version: int, **fields: object
    ) -> Appointment:
        """Restore an existing appointment from persisted data."""
        if not isinstance(status, AppointmentStatus):
            raise ValueError("Invalid persisted appointment status")
        if not isinstance(version, int) or isinstance(version, bool) or version < 1:
            raise ValueError("Appointment version must be a positive integer")
        appointment = cls(**fields)  # type: ignore[arg-type]
        appointment.__status = status
        appointment.version = version
        return appointment

    @property
    def status(self) -> AppointmentStatus:
        """The current status; it changes only through the methods below."""
        return self.__status

    @property
    def is_active(self) -> bool:
        return self.__status in (S.CONFIRMED, S.CHECKED_IN)

    def _move(self, new_status: AppointmentStatus) -> None:
        if new_status not in self._ALLOWED_TRANSITIONS[self.__status]:
            raise InvalidAppointmentTransitionError(
                "Invalid appointment transition: "
                f"{self.__status.value} -> {new_status.value}"
            )
        self.__status = new_status
        self.version += 1

    # ------------------------------------------------------------------ changes
    def cancel(self, reason: str | None, cancelled_by: UUID) -> None:
        """A patient or staff member cancels."""
        if not self.is_active:
            raise AppointmentCancellationError(
                "This appointment can no longer be cancelled"
            )
        if not isinstance(cancelled_by, UUID):
            raise AppointmentCancellationError(
                "A valid user ID is required for cancellation"
            )
        self._move(S.CANCELLED)
        self.cancellation_reason = reason.strip() if reason and reason.strip() else None
        self.cancelled_by = cancelled_by

    def cancel_for_absence(self, absence_id: UUID) -> bool:
        """The doctor is absent that day. False (no change) when already ended, so a
        redelivered absence event changes nothing."""
        if not self.is_active:
            return False
        self._move(S.CANCELLED_DOCTOR_ABSENT)
        self.absence_id = absence_id
        self.cancellation_reason = "Doctor absent"
        return True

    def reschedule(self, new_start_at: datetime, new_end_at: datetime) -> None:
        """Move to another time; the status stays CONFIRMED."""
        if self.__status != S.CONFIRMED:
            raise AppointmentReschedulingError(
                "Only confirmed appointments can be rescheduled"
            )
        self._validate_time_range(new_start_at, new_end_at)
        if self.start_at == new_start_at and self.end_at == new_end_at:
            raise AppointmentReschedulingError(
                "The new appointment time must differ from the current time"
            )
        self.start_at = new_start_at
        self.end_at = new_end_at
        self.version += 1

    def check_in(self, now: datetime) -> None:
        """The patient has arrived."""
        _require_aware(now)
        if self.__status != S.CONFIRMED:
            raise AppointmentCheckInError(
                "Only confirmed appointments can be checked in"
            )
        if now < self.start_at - self.CHECK_IN_OPENS:
            raise AppointmentCheckInError(
                "Check-in opens two hours before the appointment"
            )
        self._move(S.CHECKED_IN)
        self.checked_in_at = now

    def mark_no_show(self, now: datetime) -> None:
        """Staff note that the patient did not come."""
        _require_aware(now)
        if self.__status != S.CONFIRMED:
            raise NoShowError("Only confirmed appointments can be marked as no-show")
        if now < self.start_at:
            raise NoShowError("The appointment has not started yet")
        self._move(S.NO_SHOW)

    def complete(self) -> None:
        """The consultation took place."""
        if self.__status != S.CHECKED_IN:
            raise InvalidAppointmentTransitionError(
                "Only checked-in appointments can be completed"
            )
        self._move(S.COMPLETED)

    def late_deadline(self) -> datetime:
        return self.start_at + (self.end_at - self.start_at) * self.LATE_THRESHOLD

    def cancel_if_late(self, now: datetime) -> bool:
        """AUTO_CANCELLED_LATE when the patient has not checked in once 20% of the slot
        has passed. False when nothing changed."""
        _require_aware(now)
        if self.__status != S.CONFIRMED or now <= self.late_deadline():
            return False
        self._move(S.AUTO_CANCELLED_LATE)
        self.cancellation_reason = "Patient late"
        return True

    def expire_if_unfinished(self, now: datetime, grace: timedelta) -> bool:
        """EXPIRED when a checked-in visit was never completed, ``grace`` after its
        end.
        """
        _require_aware(now)
        if self.__status != S.CHECKED_IN or now <= self.end_at + grace:
            return False
        self._move(S.EXPIRED)
        return True
