from dataclasses import dataclass
from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.domain.entities.availability import Availability


@dataclass(frozen=True, slots=True)
class ScheduleVersion:
    """A version of a doctor's recurring schedule effective from a given instant."""

    id: UUID
    doctor_id: UUID
    effective_from: datetime
    doctor_timezone: str
    rules: tuple[Availability, ...]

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

        rule_ids = [rule.id for rule in self.rules]

        if len(rule_ids) != len(set(rule_ids)):
            raise ValueError("availability rule IDs must be unique")
