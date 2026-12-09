from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.domain.entities.availability import Availability


class ScheduleChangeStatus(StrEnum):
    """Lifecycle states of a pending schedule change."""

    PENDING = "PENDING"
    CONFLICTS_RESOLVED = "CONFLICTS_RESOLVED"
    ACTIVATED = "ACTIVATED"


@dataclass(slots=True)
class PendingScheduleChange:
    """Track a proposed schedule change until it is safely activated."""

    operation_id: UUID
    doctor_id: UUID
    effective_from: datetime
    doctor_timezone: str
    proposed_rules: tuple[Availability, ...]
    status: ScheduleChangeStatus = ScheduleChangeStatus.PENDING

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

        rule_ids = [rule.id for rule in self.proposed_rules]

        if len(rule_ids) != len(set(rule_ids)):
            raise ValueError("proposed availability rule IDs must be unique")

    def mark_conflicts_resolved(self) -> None:
        """Record that all required appointment cancellations are confirmed."""
        if self.status != ScheduleChangeStatus.PENDING:
            raise ValueError("conflicts can only be resolved from PENDING status")

        self.status = ScheduleChangeStatus.CONFLICTS_RESOLVED

    def activate(self) -> None:
        """Activate the proposed schedule after conflicts are resolved."""
        if self.status != ScheduleChangeStatus.CONFLICTS_RESOLVED:
            raise ValueError(
                "schedule can only be activated after conflicts are resolved"
            )

        self.status = ScheduleChangeStatus.ACTIVATED
