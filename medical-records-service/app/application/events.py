"""Payload of the report.* events (shared/events/schemas/report): identifiers only, never
names or medical content."""

from app.domain.entities.medical_report import MedicalReport

CREATED = "report.created"


def event_type(routing_key: str) -> str:
    """report.created -> ReportCreated"""
    return "".join(part.capitalize() for part in routing_key.replace(".", "_").split("_"))


def payload(report: MedicalReport) -> dict:
    return {
        "report_id": str(report.id),
        "appointment_id": str(report.appointment_id),
        "patient_id": str(report.patient_id),
        "doctor_id": str(report.doctor_id),
    }
