"""Text of each notification type (subject, body)."""

from datetime import datetime

from app.events import AppointmentEvent, AppointmentEventType, DoctorAbsenceRecorded


def _fmt(dt: datetime) -> str:
    return dt.strftime("%A %d %B %Y at %H:%M")


def _doctor(ev: AppointmentEvent) -> str:
    return f"Dr {ev.doctor_name}" if ev.doctor_name else "your doctor"


def _hello(name: str | None) -> str:
    return f"Hello {name}," if name else "Hello,"


def booking_confirmation(ev: AppointmentEvent) -> tuple[str, str]:
    where = f" ({ev.location})" if ev.location else ""
    return (
        "Your appointment is confirmed",
        f"{_hello(ev.patient_name)}\n\nYour appointment with {_doctor(ev)} on {_fmt(ev.start_time)}{where} "
        "is confirmed.\n\nCliniLink",
    )


def reminder(ev: AppointmentEvent, hours_before: int) -> tuple[str, str]:
    when = "tomorrow" if hours_before >= 24 else f"in {hours_before} hour(s)"
    return (
        "Appointment reminder",
        f"{_hello(ev.patient_name)}\n\nReminder: you have an appointment with {_doctor(ev)} {when}, "
        f"on {_fmt(ev.start_time)}.\nPlease arrive on time: late appointments are cancelled automatically."
        "\n\nCliniLink",
    )


def change_alert(ev: AppointmentEvent) -> tuple[str, str]:
    t = ev.event_type
    if t == AppointmentEventType.RESCHEDULED:
        before = f" from {_fmt(ev.previous_start_time)}" if ev.previous_start_time else ""
        text = f"Your appointment with {_doctor(ev)} has been moved{before} to {_fmt(ev.start_time)}."
        subject = "Your appointment has been rescheduled"
    elif t == AppointmentEventType.AUTO_CANCELLED_LATE:
        text = (f"Your appointment with {_doctor(ev)} on {_fmt(ev.start_time)} was cancelled "
                "because you arrived late. You can book a new slot in the app.")
        subject = "Your appointment was cancelled"
    else:
        text = f"Your appointment with {_doctor(ev)} on {_fmt(ev.start_time)} has been cancelled."
        subject = "Your appointment has been cancelled"
    return subject, f"{_hello(ev.patient_name)}\n\n{text}\n\nCliniLink"


def absence_alert_patient(ev: AppointmentEvent) -> tuple[str, str]:
    return (
        "Your doctor is absent: appointment cancelled",
        f"{_hello(ev.patient_name)}\n\n{_doctor(ev)} is unavailable on {_fmt(ev.start_time)}, "
        "so your appointment has been cancelled. Please book a new slot in the app.\n\nCliniLink",
    )


def absence_alert_doctor(ev: DoctorAbsenceRecorded) -> tuple[str, str]:
    return (
        "Absence recorded",
        f"{_hello(ev.doctor_name and f'Dr {ev.doctor_name}')}\n\nYour absence from {_fmt(ev.start)} "
        f"to {_fmt(ev.end)} has been recorded. Affected patients are being notified.\n\nCliniLink",
    )
