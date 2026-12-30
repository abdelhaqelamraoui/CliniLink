from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from app.application.ports.absence_repository import AbsenceRepository
from app.application.ports.availability_repository import AvailabilityRepository
from app.application.ports.pending_schedule_change_repository import (
    PendingScheduleChangeRepository,
)
from app.domain.entities.availability import Availability
from app.domain.entities.pending_schedule_change import (
    PendingScheduleChange,
    ScheduleChangeStatus,
)

from app.domain.entities.schedule_version import ScheduleVersion

class AvailabilityService:
    """Check doctor availability using schedules, absences and pending changes."""

    def __init__(
        self,
        availability_repository: AvailabilityRepository,
        absence_repository: AbsenceRepository,
        pending_schedule_change_repository: PendingScheduleChangeRepository,
    ) -> None:
        self.availability_repository = availability_repository
        self.absence_repository = absence_repository
        self.pending_schedule_change_repository = pending_schedule_change_repository

    def is_available(
        self,
        doctor_id: UUID,
        start_at: datetime,
        end_at: datetime,
    ) -> bool:
        """Check working hours and absences, excluding appointment bookings."""
        self._validate_interval(start_at, end_at)

        schedule = self.availability_repository.get_schedule_for(
            doctor_id,
            start_at,
        )

        if schedule is None:
            return False

        pending_change = self.pending_schedule_change_repository.get_pending_by_doctor(
            doctor_id
        )

        if pending_change is not None and (
            pending_change.status != ScheduleChangeStatus.ACTIVATED
        ):
            if not self._is_available_during_pending_change(
                start_at,
                end_at,
                schedule.rules,
                pending_change.proposed_rules,
                schedule.doctor_timezone,
                pending_change.effective_from,
            ):
                return False
        elif not self._is_covered_by_schedule_versions(
            doctor_id,
            start_at,
            end_at,
        ):
            return False

        return not self._overlaps_absence(doctor_id, start_at, end_at)

    def get_available_slots(
        self,
        doctor_id: UUID,
        start_date: date,
        end_date: date,
    ) -> list[tuple[datetime, datetime]]:
        """Generate available appointment intervals within an inclusive date range."""
        if start_date > end_date:
            raise ValueError("start_date must be on or before end_date")

        versions = self.availability_repository.list_versions(doctor_id)
        slots: dict[
            tuple[datetime, datetime],
            tuple[datetime, datetime],
        ] = {}

        current_date = start_date

        while current_date <= end_date:
            weekday = current_date.strftime("%A")

            for version in versions:
                timezone = ZoneInfo(version.doctor_timezone)

                for rule in version.rules:
                    if rule.day.value != weekday:
                        continue

                    rule_start = datetime.combine(
                        current_date,
                        rule.start_time,
                        tzinfo=timezone,
                    )
                    rule_end = datetime.combine(
                        current_date,
                        rule.end_time,
                        tzinfo=timezone,
                    )

                    slot_start = rule_start

                    while (
                        slot_start + timedelta(minutes=rule.slot_duration)
                        <= rule_end
                    ):
                        slot_end = slot_start + timedelta(
                            minutes=rule.slot_duration
                        )

                        if (
                            slot_start.astimezone(UTC)
                            >= version.effective_from.astimezone(UTC)
                            and self.is_available(
                                doctor_id,
                                slot_start,
                                slot_end,
                            )
                        ):
                            key = (
                                slot_start.astimezone(UTC),
                                slot_end.astimezone(UTC),
                            )
                            slots[key] = (slot_start, slot_end)

                        slot_start = slot_end

            current_date += timedelta(days=1)

        return [
            slots[key]
            for key in sorted(slots)
        ]

    @staticmethod
    def _validate_interval(start_at: datetime, end_at: datetime) -> None:
        if start_at.tzinfo is None or start_at.utcoffset() is None:
            raise ValueError("start_at must be timezone-aware")

        if end_at.tzinfo is None or end_at.utcoffset() is None:
            raise ValueError("end_at must be timezone-aware")

        if start_at.astimezone(UTC) >= end_at.astimezone(UTC):
            raise ValueError("end_at must be after start_at")

    def _is_available_during_pending_change(
        self,
        start_at: datetime,
        end_at: datetime,
        current_rules: tuple[Availability, ...],
        proposed_rules: tuple[Availability, ...],
        doctor_timezone: str,
        effective_from: datetime,
    ) -> bool:
        start_utc = start_at.astimezone(UTC)
        end_utc = end_at.astimezone(UTC)
        effective_utc = effective_from.astimezone(UTC)

        if start_utc < effective_utc < end_utc:
            return self._is_covered_by_rules(
                start_at,
                effective_from,
                current_rules,
                doctor_timezone,
            ) and self._is_covered_by_rules(
                effective_from,
                end_at,
                proposed_rules,
                doctor_timezone,
            )

        if end_utc <= effective_utc:
            return self._is_covered_by_rules(
                start_at,
                end_at,
                current_rules,
                doctor_timezone,
            )

        return self._is_covered_by_rules(
            start_at,
            end_at,
            current_rules,
            doctor_timezone,
        ) and self._is_covered_by_rules(
            start_at,
            end_at,
            proposed_rules,
            doctor_timezone,
        )

    def _is_covered_by_schedule_versions(
        self,
        doctor_id: UUID,
        start_at: datetime,
        end_at: datetime,
    ) -> bool:
        """Check each interval segment against its effective schedule version."""
        versions = self.availability_repository.list_versions(doctor_id)

        if not versions:
            return False

        start_utc = start_at.astimezone(UTC)
        end_utc = end_at.astimezone(UTC)

        boundaries = sorted(
            {
                version.effective_from.astimezone(UTC)
                for version in versions
                if start_utc < version.effective_from.astimezone(UTC) < end_utc
            }
        )

        boundaries_with_end = [start_at, *boundaries, end_at]

        for segment_start, segment_end in zip(
            boundaries_with_end,
            boundaries_with_end[1:],
            strict=False,
        ):
            segment_start_utc = segment_start.astimezone(UTC)

            eligible_versions = [
                version
                for version in versions
                if version.effective_from.astimezone(UTC) <= segment_start_utc
            ]

            if not eligible_versions:
                return False

            effective_version = max(
                eligible_versions,
                key=lambda version: version.effective_from.astimezone(UTC),
            )

            if not self._is_covered_by_rules(
                segment_start,
                segment_end,
                effective_version.rules,
                effective_version.doctor_timezone,
            ):
                return False

        return True

    @staticmethod
    def _is_covered_by_rules(
        start_at: datetime,
        end_at: datetime,
        rules: tuple[Availability, ...] | list[Availability],
        doctor_timezone: str,
    ) -> bool:
        timezone = ZoneInfo(doctor_timezone)
        local_start = start_at.astimezone(timezone)
        local_end = end_at.astimezone(timezone)

        if local_start.date() != local_end.date():
            return False

        weekday = local_start.strftime("%A")
        local_start_time = local_start.timetz().replace(tzinfo=None)
        local_end_time = local_end.timetz().replace(tzinfo=None)

        return any(
            rule.day.value == weekday
            and rule.start_time <= local_start_time
            and rule.end_time >= local_end_time
            for rule in rules
        )

    def _overlaps_absence(
        self,
        doctor_id: UUID,
        start_at: datetime,
        end_at: datetime,
    ) -> bool:
        for absence in self.absence_repository.list_by_doctor(doctor_id):
            if (
                absence.start_date.tzinfo is None
                or absence.start_date.utcoffset() is None
                or absence.end_date.tzinfo is None
                or absence.end_date.utcoffset() is None
            ):
                raise ValueError("absence timestamps must be timezone-aware")

            absence_start_utc = absence.start_date.astimezone(UTC)
            absence_end_utc = absence.end_date.astimezone(UTC)

            if absence_start_utc < end_at.astimezone(
                UTC
            ) and absence_end_utc > start_at.astimezone(UTC):
                return True

        return False

    def request_schedule_change(
        self,
        doctor_id: UUID,
        effective_from: datetime,
        doctor_timezone: str,
        rules: tuple[Availability, ...],
        operation_id: UUID,
    ) -> PendingScheduleChange:
        """Register a proposed schedule change for a doctor."""

        if effective_from.tzinfo is None or effective_from.utcoffset() is None:
            raise ValueError("effective_from must be timezone-aware")

        ZoneInfo(doctor_timezone)

        if not rules:
            raise ValueError("At least one availability rule is required")

        if self.pending_schedule_change_repository.get_pending_by_doctor(
            doctor_id
        ) is not None:
            raise ValueError("A schedule change is already pending")

        change = PendingScheduleChange(
            operation_id=operation_id,
            doctor_id=doctor_id,
            effective_from=effective_from,
            doctor_timezone=doctor_timezone,
            proposed_rules=rules,
        )

        self.pending_schedule_change_repository.save(change)

        return change

    def activate_schedule_change(
        self,
        operation_id: UUID,
    ) -> ScheduleVersion:
        """Activate a schedule change after conflict resolution."""
        change = (
            self.pending_schedule_change_repository.get_by_operation_id(
                operation_id
            )
        )

        if change is None:
            raise LookupError("pending schedule change not found")

        # This raises if the change has not reached CONFLICTS_RESOLVED.
        change.activate()

        version = ScheduleVersion(
            id=uuid4(),
            doctor_id=change.doctor_id,
            effective_from=change.effective_from,
            doctor_timezone=change.doctor_timezone,
            rules=change.proposed_rules,
        )

        self.pending_schedule_change_repository.activate(
            change,
            version,
        )

        return version