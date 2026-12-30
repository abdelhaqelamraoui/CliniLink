"""Who may read and write reports.

- A patient reads their own reports.
- A doctor reads the reports they wrote.
- STAFF, ADMIN and SUPER_ADMIN give no access: the architecture document allows it only
  "if explicitly permitted" (Table 27), and no such permission is defined yet. Someone who
  also has the PATIENT or DOCTOR role keeps what that role gives.
"""

from uuid import UUID

from app.application.dto.viewer import Viewer
from app.application.exceptions.report_exceptions import AccessDeniedError
from app.domain.entities.medical_report import MedicalReport


def is_patient_of(viewer: Viewer, report: MedicalReport) -> bool:
    return viewer.is_patient and viewer.user_id == report.patient_id


def is_author_of(viewer: Viewer, report: MedicalReport) -> bool:
    return viewer.is_doctor and viewer.user_id == report.doctor_id


def can_read(viewer: Viewer, report: MedicalReport) -> bool:
    return is_patient_of(viewer, report) or is_author_of(viewer, report)


def visible_to(viewer: Viewer, report: MedicalReport) -> MedicalReport:
    """The report as this viewer may see it: ``doctor_notes`` only for its author, until the
    team decides whether patients may read them."""
    return report if is_author_of(viewer, report) else report.without_doctor_notes()


def require_patient_reports(viewer: Viewer, patient_id: UUID) -> None:
    if not viewer.is_patient or viewer.user_id != patient_id:
        raise AccessDeniedError("You can only see your own reports.")


def require_doctor_reports(viewer: Viewer, doctor_id: UUID) -> None:
    if not viewer.is_doctor or viewer.user_id != doctor_id:
        raise AccessDeniedError("You can only see the reports you wrote.")


def require_doctor(viewer: Viewer) -> None:
    if not viewer.is_doctor:
        raise AccessDeniedError("Only doctors write medical reports.")
