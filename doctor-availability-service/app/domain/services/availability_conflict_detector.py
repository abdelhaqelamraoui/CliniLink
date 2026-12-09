from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.domain.entities.availability import Availability
from app.domain.value_objects.appointment_interval import AppointmentInterval


class AvailabilityConflictDetector:
    """Detect appointments outside a doctor's proposed weekly schedule."""

    def find_conflicts(
        self,
        appointments: tuple[AppointmentInterval, ...],
        availability_rules: list[Availability],
        doctor_timezone: str,
    ) -> tuple[AppointmentInterval, ...]:
        """Return appointments not fully covered by proposed working hours."""
        try:
            timezone = ZoneInfo(doctor_timezone)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"unknown doctor timezone: {doctor_timezone}") from exc

        conflicts = []

        for appointment in appointments:
            local_start = appointment.start_at.astimezone(timezone)
            local_end = appointment.end_at.astimezone(timezone)

            matching_rule = any(
                rule.day.value == local_start.strftime("%A")
                and rule.start_time <= local_start.time().replace(tzinfo=None)
                and rule.end_time >= local_end.time().replace(tzinfo=None)
                and local_start.date() == local_end.date()
                for rule in availability_rules
            )

            if not matching_rule:
                conflicts.append(appointment)

        return tuple(conflicts)
