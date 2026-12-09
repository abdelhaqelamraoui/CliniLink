"""Medical reports (FR11, FR17). Only the consultation's doctor writes one, once, after the
visit is completed; only the patient, the author and staff read it. report.created tells
notification-service to inform the patient (identifiers only, no medical content)."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.appointments import AppointmentClient
from app.auth import Viewer
from app.errors import ConflictError, ForbiddenError, NotFoundError
from app.models import CompletedVisitModel, OutboxModel, ReportModel

PRODUCER = "medical-records-service"
REPORT_CREATED = "report.created"


def created_envelope(report: ReportModel, correlation_id: str | None) -> dict:
    event_id = uuid.uuid4()
    return {
        "event_id": str(event_id),
        "event_type": "ReportCreated",
        "event_version": 1,
        "aggregate_id": str(report.id),
        "aggregate_version": 1,
        "occurred_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "correlation_id": correlation_id or str(event_id),
        "producer": PRODUCER,
        "payload": {
            "report_id": str(report.id),
            "appointment_id": str(report.appointment_id),
            "patient_id": str(report.patient_id),
            "doctor_id": str(report.doctor_id),
        },
    }


def create(
    db: Session,
    appointments: AppointmentClient,
    viewer: Viewer,
    appointment_id: uuid.UUID,
    diagnosis: str,
    prescription: str,
    notes: str,
    correlation_id: str | None = None,
) -> ReportModel:
    if not viewer.is_doctor:
        raise ForbiddenError("Only doctors write medical reports.")
    if db.scalar(select(ReportModel.id).where(ReportModel.appointment_id == appointment_id)):
        raise ConflictError("REPORT_EXISTS", "This consultation already has a report.")
    # appointment-service is the authority on the status (the appointment.completed
    # projection may lag behind) and gives the names copied at booking.
    appt = appointments.get(appointment_id)
    if appt is None or appt.doctor_id != viewer.user_id:
        raise NotFoundError("Appointment not found.")
    if appt.status != "COMPLETED":
        raise ConflictError("NOT_COMPLETED", "A report is written once the visit is completed.")
    report = ReportModel(
        id=uuid.uuid4(),
        appointment_id=appointment_id,
        patient_id=appt.patient_id,
        doctor_id=appt.doctor_id,
        patient_name=appt.patient_name,
        doctor_name=appt.doctor_name,
        specialty=appt.specialty,
        facility_name=appt.facility_name,
        visit_date=appt.appointment_date,
        diagnosis=diagnosis.strip(),
        prescription=prescription.strip(),
        notes=notes.strip(),
    )
    env = created_envelope(report, correlation_id)
    db.add(report)
    db.add(
        OutboxModel(event_id=uuid.UUID(env["event_id"]), routing_key=REPORT_CREATED, envelope=env)
    )
    try:
        db.commit()
    except IntegrityError as e:  # two submissions at once: the unique index decides
        db.rollback()
        raise ConflictError("REPORT_EXISTS", "This consultation already has a report.") from e
    return report


def can_read(viewer: Viewer, report: ReportModel) -> bool:
    return viewer.user_id in (report.patient_id, report.doctor_id) or viewer.is_staff


def get(db: Session, viewer: Viewer, report_id: uuid.UUID) -> ReportModel:
    report = db.get(ReportModel, report_id)
    if report is None or not can_read(viewer, report):
        raise NotFoundError("Report not found.")
    return report


def _list(db: Session, *where) -> list[ReportModel]:
    return list(
        db.scalars(select(ReportModel).where(*where).order_by(ReportModel.visit_date.desc()))
    )


def for_patient(db: Session, viewer: Viewer, patient_id: uuid.UUID) -> list[ReportModel]:
    if viewer.user_id != patient_id and not viewer.is_staff:
        raise ForbiddenError("You can only see your own reports.")
    return _list(db, ReportModel.patient_id == patient_id)


def for_doctor(db: Session, viewer: Viewer, doctor_id: uuid.UUID) -> list[ReportModel]:
    if viewer.user_id != doctor_id and not viewer.is_staff:
        raise ForbiddenError("You can only see the reports you wrote.")
    return _list(db, ReportModel.doctor_id == doctor_id)


def pending(db: Session, viewer: Viewer) -> list[CompletedVisitModel]:
    """The doctor's completed visits that have no report yet (from appointment.completed)."""
    if not viewer.is_doctor:
        raise ForbiddenError("Only doctors write medical reports.")
    written = select(ReportModel.appointment_id)
    return list(
        db.scalars(
            select(CompletedVisitModel)
            .where(
                CompletedVisitModel.doctor_id == viewer.user_id,
                CompletedVisitModel.appointment_id.not_in(written),
            )
            .order_by(CompletedVisitModel.visit_date.desc())
        )
    )
