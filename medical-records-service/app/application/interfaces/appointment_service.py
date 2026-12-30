from abc import ABC, abstractmethod
from uuid import UUID

from app.domain.value_objects.visit import Visit


class AppointmentService(ABC):
    """appointment-service (MS3): whose appointment is it, and did it take place?

    Implemented for both versions of its internal API, see app/appointments.py."""

    @abstractmethod
    def get(self, appointment_id: UUID, doctor_id: UUID) -> Visit | None:
        """The appointment that this doctor wants to report on, or None when it does not
        exist. The caller still checks its doctor and status. Raises VisitNotCompletedError
        when appointment-service only says that it is not a completed visit of this doctor,
        and UnavailableError when it cannot answer."""
