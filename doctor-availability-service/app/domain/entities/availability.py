from dataclasses import dataclass
from datetime import time
from enum import StrEnum
from uuid import UUID


class DayOfWeek(StrEnum):
    MONDAY = "Monday"
    TUESDAY = "Tuesday"
    WEDNESDAY = "Wednesday"
    THURSDAY = "Thursday"
    FRIDAY = "Friday"
    SATURDAY = "Saturday"
    SUNDAY = "Sunday"


@dataclass(frozen=True, slots=True)
class Availability:
    """Doctor working-hours rule based on Figure 3.2."""

    id: UUID
    day: DayOfWeek
    start_time: time
    end_time: time
    slot_duration: int

    def __post_init__(self) -> None:
        if self.start_time >= self.end_time:
            raise ValueError("end_time must be after start_time")

        if self.slot_duration <= 0:
            raise ValueError("slot_duration must be positive")
