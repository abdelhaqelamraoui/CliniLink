from abc import ABC, abstractmethod
from typing import Any
from uuid import UUID


class RatingsClient(ABC):
    @abstractmethod
    async def get_doctor_ratings(self, doctor_id: UUID) -> Any:
        """Retrieve ratings from the Feedback and Ratings service."""
        raise NotImplementedError