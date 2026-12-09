from dataclasses import dataclass
from datetime import date
from uuid import UUID


@dataclass(slots=True)
class Absence:
    """Doctor absence (Figure 3.2): whole clinic-local days, both ends included."""

    id: UUID
    from_date: date
    to_date: date
    reason: str

    def __post_init__(self) -> None:
        if self.from_date > self.to_date:
            raise ValueError("the absence must end on or after its first day")
        self.reason = self.reason.strip()
        if not self.reason or len(self.reason) > 255:
            raise ValueError("a reason of 1 to 255 characters is required")

    def covers(self, day: date) -> bool:
        return self.from_date <= day <= self.to_date

    def overlaps(self, other: Absence) -> bool:
        return self.from_date <= other.to_date and other.from_date <= self.to_date
