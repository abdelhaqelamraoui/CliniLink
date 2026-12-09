
from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class AvailabilityChangeResult:
    """Result returned after processing an availability change."""

    operation_id: UUID
    success: bool
    cancelled_appointment_ids: tuple[UUID, ...] = ()
    failure_reason: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "cancelled_appointment_ids",
            tuple(self.cancelled_appointment_ids),
        )

        if not isinstance(self.success, bool):
            raise TypeError("Success must be a boolean")

        if not all(
            isinstance(appointment_id, UUID)
            for appointment_id in self.cancelled_appointment_ids
        ):
            raise TypeError("All appointment IDs must be UUID instances")

        if len(set(self.cancelled_appointment_ids)) != len(
            self.cancelled_appointment_ids
        ):
            raise ValueError("Cancelled appointment IDs must be unique")

        if self.success and self.failure_reason is not None:
            raise ValueError("A successful result cannot have a failure reason")

        if not self.success and (
            not isinstance(self.failure_reason, str)
            or not self.failure_reason.strip()
        ):
            raise ValueError("A failed result must include a failure reason")
