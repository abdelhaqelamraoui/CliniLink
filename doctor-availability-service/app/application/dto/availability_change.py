from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


def _require_aware_datetime(value: datetime, field_name: str) -> None:
    """Require a datetime that identifies an unambiguous instant."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must be timezone-aware")


@dataclass(frozen=True, slots=True)
class ReservedAppointment:
    """Appointment data MS3 exposes to MS2 for conflict detection."""

    appointment_id: UUID
    start_at: datetime
    end_at: datetime

    def __post_init__(self) -> None:
        _require_aware_datetime(self.start_at, "start_at")
        _require_aware_datetime(self.end_at, "end_at")

        if self.start_at >= self.end_at:
            raise ValueError("end_at must be after start_at")


@dataclass(frozen=True, slots=True)
class ReservedAppointmentsRequest:
    """Paginated request for future RESERVED appointments from MS3."""

    doctor_id: UUID
    effective_from: datetime
    page_size: int = 100
    cursor: str | None = None

    def __post_init__(self) -> None:
        _require_aware_datetime(self.effective_from, "effective_from")

        if not 1 <= self.page_size <= 500:
            raise ValueError("page_size must be between 1 and 500")

        if self.cursor is not None and not self.cursor.strip():
            raise ValueError("cursor cannot be empty")


@dataclass(frozen=True, slots=True)
class ReservedAppointmentsPage:
    """One page of RESERVED appointments returned by MS3."""

    appointments: tuple[ReservedAppointment, ...]
    next_cursor: str | None = None

    def __post_init__(self) -> None:
        if self.next_cursor is not None and not self.next_cursor.strip():
            raise ValueError("next_cursor cannot be empty")


@dataclass(frozen=True, slots=True)
class AvailabilityChangeRequest:
    """Idempotent request for MS3 to cancel appointments identified by MS2."""

    operation_id: UUID
    doctor_id: UUID
    appointment_ids: tuple[UUID, ...]
    cancellation_reason: str

    def __post_init__(self) -> None:
        if not self.appointment_ids:
            raise ValueError("at least one appointment ID is required")

        if len(set(self.appointment_ids)) != len(self.appointment_ids):
            raise ValueError("appointment IDs must be unique")

        if not self.cancellation_reason.strip():
            raise ValueError("cancellation_reason cannot be empty")


@dataclass(frozen=True, slots=True)
class AppointmentCancellationOutcome:
    """MS3's outcome for one appointment in a cancellation request."""

    appointment_id: UUID
    current_status: str
    cancelled: bool

    def __post_init__(self) -> None:
        if not self.current_status.strip():
            raise ValueError("current_status cannot be empty")

        if self.cancelled and self.current_status != "CANCELLED":
            raise ValueError("a cancelled appointment must have CANCELLED status")


@dataclass(frozen=True, slots=True)
class AvailabilityChangeResult:
    """Result of MS3's idempotent cancellation operation."""

    operation_id: UUID
    success: bool
    outcomes: tuple[AppointmentCancellationOutcome, ...]
    failure_reason: str | None = None

    def __post_init__(self) -> None:
        appointment_ids = [item.appointment_id for item in self.outcomes]

        if len(appointment_ids) != len(set(appointment_ids)):
            raise ValueError("cancellation outcomes must have unique appointment IDs")

        if self.success and self.failure_reason is not None:
            raise ValueError("a successful result cannot have a failure reason")

        if not self.success and not self.failure_reason:
            raise ValueError("a failed result must include a failure reason")

        if not self.success and any(item.cancelled for item in self.outcomes):
            raise ValueError("a failed atomic operation cannot report cancellations")
