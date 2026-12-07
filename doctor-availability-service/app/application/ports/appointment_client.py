from abc import ABC, abstractmethod
from uuid import UUID

from app.domain.entities.availability import Availability


class AppointmentClient(ABC):
    """Port for managing conflicting appointments through MS3."""

    @abstractmethod
    def cancel_conflicting_appointments(
        self,
        doctor_id: UUID,
        availability_rules: list[Availability],
    ) -> list[UUID]:
        """Cancel confirmed appointments incompatible with the proposed schedule.

        availability_rules represents the doctor's complete resulting
        weekly availability, not only the rule being changed.

        Returns the IDs of appointments successfully cancelled.
        Returns an empty list when no confirmed appointments conflict.
        Raises an exception if the cancellations cannot be completed.

        MS3 must coordinate this operation safely with concurrent bookings.
        """
        raise NotImplementedError
