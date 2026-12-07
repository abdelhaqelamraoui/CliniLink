from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(slots=True)
class Absence:
    """Doctor absence based on Figure 3.2."""

    id: UUID
    start_date: datetime
    end_date: datetime
    reason: str

    def __post_init__(self) -> None:
        if self.start_date >= self.end_date:
            raise ValueError("end_date must be after start_date")
