"""Text of each notification type (subject, body)."""

from datetime import date, datetime

from app.contacts import Contact


def when(dt: datetime) -> str:
    return dt.strftime("%A %d %B %Y at %H:%M")


def day(d: date) -> str:
    return d.strftime("%A %d %B %Y")


def doctor_name(doctor: Contact | None) -> str:
    return f"Dr {doctor.last_name}" if doctor and doctor.last_name else "your doctor"


def hello(person: Contact | None, title: str = "") -> str:
    name = person.first_name if person and person.first_name else None
    if title and person and person.last_name:
        name = f"{title} {person.last_name}"
    return f"Hello {name}," if name else "Hello,"


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:]


def _sign(text: str) -> str:
    return f"{text}\n\nCliniLink"


def booking_confirmation(patient: Contact | None, doctor: Contact | None, start: datetime) -> tuple[str, str]:
    return (
        "Your appointment is confirmed",
        _sign(f"{hello(patient)}\n\nYour appointment with {doctor_name(doctor)} on {when(start)} is confirmed."),
    )


def reminder(patient: Contact | None, doctor: Contact | None, start: datetime, hours_before: int) -> tuple[str, str]:
    soon = "tomorrow" if hours_before >= 24 else f"in {hours_before} hour(s)"
    return (
        "Appointment reminder",
        _sign(f"{hello(patient)}\n\nReminder: you have an appointment with {doctor_name(doctor)} {soon}, "
              f"on {when(start)}.\nPlease arrive on time: late appointments are cancelled automatically."),
    )


def rescheduled(patient: Contact | None, doctor: Contact | None, start: datetime,
                previous: datetime | None) -> tuple[str, str]:
    before = f" from {when(previous)}" if previous else ""
    return (
        "Your appointment has been rescheduled",
        _sign(f"{hello(patient)}\n\nYour appointment with {doctor_name(doctor)} has been moved{before} "
              f"to {when(start)}."),
    )


def cancelled(patient: Contact | None, doctor: Contact | None, start: datetime) -> tuple[str, str]:
    return (
        "Your appointment has been cancelled",
        _sign(f"{hello(patient)}\n\nYour appointment with {doctor_name(doctor)} on {when(start)} "
              "has been cancelled."),
    )


def auto_cancelled_late(patient: Contact | None, doctor: Contact | None, start: datetime) -> tuple[str, str]:
    return (
        "Your appointment was cancelled",
        _sign(f"{hello(patient)}\n\nYour appointment with {doctor_name(doctor)} on {when(start)} was "
              "cancelled because you arrived late. You can book a new slot in the app."),
    )


def absence_alert_patient(patient: Contact | None, doctor: Contact | None, start: datetime) -> tuple[str, str]:
    return (
        "Your doctor is absent: appointment cancelled",
        _sign(f"{hello(patient)}\n\n{doctor_name(doctor)} is unavailable on {when(start)}, so your "
              "appointment has been cancelled. Please book a new slot in the app."),
    )


def absence_alert_doctor(doctor: Contact | None, first: date, last: date) -> tuple[str, str]:
    period = f"on {day(first)}" if first == last else f"from {day(first)} to {day(last)}"
    return (
        "Absence recorded",
        _sign(f"{hello(doctor, 'Dr')}\n\nYour absence {period} has been recorded. "
              "Your appointments in this period are being cancelled and the patients notified."),
    )


def report_available(patient: Contact | None, doctor: Contact | None) -> tuple[str, str]:
    return (
        "Your medical report is available",
        _sign(f"{hello(patient)}\n\n{_capital(doctor_name(doctor))} has written the report of your "
              "consultation. You can read it in the app."),
    )
