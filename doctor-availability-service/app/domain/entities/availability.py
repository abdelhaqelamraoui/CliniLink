from dataclasses import dataclass
from datetime import time


@dataclass(frozen=True, slots=True)
class WorkingDay:
    """A doctor's working hours on one weekday (1 = Monday ... 7 = Sunday, ISO)."""

    weekday: int
    enabled: bool
    start: time
    end: time

    def __post_init__(self) -> None:
        if not 1 <= self.weekday <= 7:
            raise ValueError("weekday must be between 1 (Monday) and 7 (Sunday)")
        if self.start >= self.end:
            raise ValueError("the working day must end after it starts")

    def contains(self, start: time, end: time) -> bool:
        return self.enabled and self.start <= start and end <= self.end


DEFAULT_START, DEFAULT_END = time(9, 0), time(17, 0)


def full_week(days: list[WorkingDay]) -> list[WorkingDay]:
    """All seven weekdays, Monday first; a missing day is a disabled 09:00-17:00."""
    by_day = {d.weekday: d for d in days}
    return [
        by_day.get(n) or WorkingDay(n, False, DEFAULT_START, DEFAULT_END)
        for n in range(1, 8)
    ]


def validate_week(days: list[WorkingDay]) -> None:
    weekdays = [d.weekday for d in days]
    if len(weekdays) != len(set(weekdays)):
        raise ValueError("each weekday may appear only once")
