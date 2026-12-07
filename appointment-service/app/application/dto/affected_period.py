
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class AffectedPeriod:
    """A timezone-aware period affected by a doctor's availability change."""

    start_at: datetime
    end_at: datetime

    def __post_init__(self) -> None:
        if (
            self.start_at.tzinfo is None
            or self.start_at.utcoffset() is None
            or self.end_at.tzinfo is None
            or self.end_at.utcoffset() is None
        ):
            raise ValueError("Affected period times must be timezone-aware")

        if self.start_at >= self.end_at:
            raise ValueError("Affected period start must be before its end")
