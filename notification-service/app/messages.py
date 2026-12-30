"""The text of each notification. The email subject depends only on the type."""

from datetime import date, datetime

from app.contacts import Contact
from app.models import NotificationType

SUBJECTS = {
    NotificationType.BOOKING_CONFIRMATION: "Your appointment is confirmed",
    NotificationType.APPOINTMENT_REMINDER: "Appointment reminder",
    NotificationType.ABSENCE_ALERT: "Doctor absence",
    NotificationType.CHANGE_ALERT: "Your appointment has changed",
}


def when(dt: datetime) -> str:
    return dt.strftime("%A %d %B %Y at %H:%M")


def day(d: date) -> str:
    return d.strftime("%A %d %B %Y")


def doctor_name(doctor: Contact | None) -> str:
    return f"Dr {doctor.last_name}" if doctor and doctor.last_name else "your doctor"


def patient_name(patient: Contact | None) -> str:
    names = [n for n in (patient.first_name, patient.last_name) if n] if patient else []
    return " ".join(names) or "A patient"


def hello(person: Contact | None, title: str = "") -> str:
    name = person.first_name if person and person.first_name else None
    if title and person and person.last_name:
        name = f"{title} {person.last_name}"
    return f"Hello {name}," if name else "Hello,"


def _sign(text: str) -> str:
    return f"{text}\n\nCliniLink"


def booking_confirmation(patient: Contact | None, doctor: Contact | None, start: datetime) -> str:
    return _sign(f"{hello(patient)}\n\nYour appointment with {doctor_name(doctor)} on {when(start)} is confirmed.")


def reminder(patient: Contact | None, doctor: Contact | None, start: datetime, hours_before: int) -> str:
    soon = "tomorrow" if hours_before >= 24 else f"in {hours_before} hour(s)"
    return _sign(f"{hello(patient)}\n\nReminder: you have an appointment with {doctor_name(doctor)} {soon}, "
                 f"on {when(start)}.\nPlease arrive on time: late appointments are cancelled automatically.")


def rescheduled(patient: Contact | None, doctor: Contact | None, start: datetime,
                previous: datetime | None) -> str:
    before = f" from {when(previous)}" if previous else ""
    return _sign(f"{hello(patient)}\n\nYour appointment with {doctor_name(doctor)} has been moved{before} "
                 f"to {when(start)}.")


def cancelled(patient: Contact | None, doctor: Contact | None, start: datetime) -> str:
    return _sign(f"{hello(patient)}\n\nYour appointment with {doctor_name(doctor)} on {when(start)} "
                 "has been cancelled.")


def doctor_rescheduled(doctor: Contact | None, patient: Contact | None, start: datetime,
                       previous: datetime | None) -> str:
    before = f" from {when(previous)}" if previous else ""
    return _sign(f"{hello(doctor, 'Dr')}\n\n{patient_name(patient)}'s appointment with you has been moved{before} "
                 f"to {when(start)}.")


def doctor_cancelled(doctor: Contact | None, patient: Contact | None, start: datetime) -> str:
    return _sign(f"{hello(doctor, 'Dr')}\n\n{patient_name(patient)}'s appointment with you on {when(start)} "
                 "has been cancelled.")


def absence_alert_patient(patient: Contact | None, doctor: Contact | None, start: datetime) -> str:
    return _sign(f"{hello(patient)}\n\n{doctor_name(doctor)} is unavailable on {when(start)}, so your "
                 "appointment has been cancelled. Please book a new slot in the app.")


def absence_alert_doctor(doctor: Contact | None, first: date, last: date) -> str:
    period = f"on {day(first)}" if first == last else f"from {day(first)} to {day(last)}"
    return _sign(f"{hello(doctor, 'Dr')}\n\nYour absence {period} has been recorded. "
                 "Your appointments in this period are being cancelled and the patients notified.")
