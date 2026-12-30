from dataclasses import dataclass
from uuid import UUID

from app.application import events
from app.application.access import require_doctor
from app.application.dto.viewer import Viewer
from app.application.exceptions.report_exceptions import NotFoundError
from app.application.interfaces.appointment_service import AppointmentService
from app.application.interfaces.unit_of_work import UnitOfWork
from app.domain.entities.medical_report import MedicalReport
from app.domain.exceptions.report_exceptions import ReportExistsError


@dataclass(frozen=True, slots=True)
class CreateReportRequest:
    appointment_id: UUID
    diagnosis: str
    prescription: str = ""
    notes: str = ""
    follow_up_recommended: bool | None = None
    doctor_notes: str | None = None
    correlation_id: str | None = None


class CreateReportUseCase:
    """Write the report of a completed consultation and publish report.created, in one
    transaction. Only the consultation's doctor may, once.

    appointment-service is the authority on the status: the appointment.completed projection
    may lag behind. Two simultaneous submissions are settled by the database."""

    def __init__(self, unit_of_work: UnitOfWork, appointments: AppointmentService) -> None:
        self.unit_of_work = unit_of_work
        self.appointments = appointments

    def execute(self, request: CreateReportRequest, viewer: Viewer) -> MedicalReport:
        require_doctor(viewer)
        repo = self.unit_of_work.report_repository
        visit = self.appointments.get(request.appointment_id, viewer.user_id)
        if visit is None or visit.doctor_id != viewer.user_id:
            raise NotFoundError("Appointment not found.")
        # After the check above: another doctor must not learn that a report exists.
        if repo.exists_for_appointment(request.appointment_id):
            raise ReportExistsError("This consultation already has a report.")
        try:
            report = MedicalReport.write(
                visit,
                diagnosis=request.diagnosis,
                prescription=request.prescription,
                notes=request.notes,
                follow_up_recommended=request.follow_up_recommended,
                doctor_notes=request.doctor_notes,
            )
            repo.add(report)
            self.unit_of_work.record_event(
                events.CREATED, report, events.payload(report), request.correlation_id
            )
            self.unit_of_work.commit()
            return report
        except Exception:
            self.unit_of_work.rollback()
            raise
