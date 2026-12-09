"""Payloads of the appointment.* events (shared/events/schemas/appointment). Dates and
times are clinic-local; events carry identifiers only, never names or contact data."""

from datetime import datetime
from zoneinfo import ZoneInfo

from app.domain.entities.appointment import Appointment

BOOKED = "appointment.booked"
RESCHEDULED = "appointment.rescheduled"
CANCELLED = "appointment.cancelled"
CHECKED_IN = "appointment.checked_in"
COMPLETED = "appointment.completed"
AUTO_CANCELLED_LATE = "appointment.auto_cancelled_late"
CANCELLED_DOCTOR_ABSENT = "appointment.cancelled_doctor_absent"
NO_SHOW = "appointment.no_show"
EXPIRED = "appointment.expired"


def event_type(routing_key: str) -> str:
    """appointment.cancelled_doctor_absent -> AppointmentCancelledDoctorAbsent"""
    return "".join(
        part.capitalize() for part in routing_key.replace(".", "_").split("_")
    )


def local_parts(start: datetime, end: datetime, tz: ZoneInfo) -> dict:
    s, e = start.astimezone(tz), end.astimezone(tz)
    return {
        "appointment_date": s.date().isoformat(),
        "start_time": s.strftime("%H:%M"),
        "end_time": e.strftime("%H:%M"),
    }


def payload(appointment: Appointment, tz: ZoneInfo, **extra: object) -> dict:
    return {
        "patient_id": str(appointment.patient_id),
        "doctor_id": str(appointment.doctor_id),
        "facility_id": str(appointment.facility_id),
        "resource_id": None,
        **local_parts(appointment.start_at, appointment.end_at, tz),
        **extra,
    }
