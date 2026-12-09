from abc import ABC, abstractmethod

from app.application.dto.availability_change import (
    AvailabilityChangeRequest,
    AvailabilityChangeResult,
    ReservedAppointmentsPage,
    ReservedAppointmentsRequest,
)


class AppointmentClient(ABC):
    """Port for communicating with MS3's appointment management service."""

    @abstractmethod
    def get_reserved_appointments(
        self,
        request: ReservedAppointmentsRequest,
    ) -> ReservedAppointmentsPage:
        """Retrieve one page of future RESERVED appointments for a doctor."""
        raise NotImplementedError

    @abstractmethod
    def cancel_appointments(
        self,
        request: AvailabilityChangeRequest,
    ) -> AvailabilityChangeResult:
        """Request atomic, idempotent cancellation of specified appointments."""
        raise NotImplementedError
