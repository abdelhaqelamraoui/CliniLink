from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


@dataclass(frozen=True, slots=True)
class ScheduleChangeContext:
    """Context required to process a recurring schedule change."""

    effective_from: datetime
    doctor_timezone: str

    def __post_init__(self) -> None:
        if (
            self.effective_from.tzinfo is None
            or self.effective_from.utcoffset() is None
        ):
            raise ValueError("effective_from must be timezone-aware")

        try:
            ZoneInfo(self.doctor_timezone)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(
                f"unknown doctor timezone: {self.doctor_timezone}"
            ) from exc
