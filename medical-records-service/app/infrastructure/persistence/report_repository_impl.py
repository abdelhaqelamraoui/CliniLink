from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domain.entities.medical_report import MedicalReport
from app.domain.exceptions.report_exceptions import ReportExistsError
from app.domain.repositories.report_repository import ReportRepository
from app.models import ReportModel

# Fields copied as they are between the entity and the row.
_FIELDS = (
    "id",
    "appointment_id",
    "patient_id",
    "doctor_id",
    "patient_name",
    "doctor_name",
    "specialty",
    "facility_name",
    "visit_date",
    "diagnosis",
    "prescription",
    "notes",
    "follow_up_recommended",
    "doctor_notes",
    "created_at",
)

# How PostgreSQL and SQLite name the "one report per appointment" rule.
_ONE_PER_APPOINTMENT = (
    "reports_appointment_id_key",
    "unique constraint failed: reports.appointment_id",
)


class SqlAlchemyReportRepository(ReportRepository):
    """SQLAlchemy implementation of the report repository."""

    def __init__(self, session: Session) -> None:
        self.session = session

    @staticmethod
    def _to_domain(model: ReportModel) -> MedicalReport:
        return MedicalReport(**{name: getattr(model, name) for name in _FIELDS})

    def _find(self, condition) -> list[MedicalReport]:
        rows = self.session.scalars(
            select(ReportModel).where(condition).order_by(ReportModel.visit_date.desc())
        )
        return [self._to_domain(row) for row in rows]

    def get_by_id(self, report_id: UUID) -> MedicalReport | None:
        model = self.session.get(ReportModel, report_id)
        return None if model is None else self._to_domain(model)

    def exists_for_appointment(self, appointment_id: UUID) -> bool:
        statement = select(ReportModel.id).where(ReportModel.appointment_id == appointment_id)
        return self.session.scalar(statement) is not None

    def add(self, report: MedicalReport) -> None:
        self.session.add(ReportModel(**{name: getattr(report, name) for name in _FIELDS}))
        try:
            self.session.flush()
        except IntegrityError as e:  # two submissions at once: the unique index decides
            message = str(e.orig).lower()
            if any(name in message for name in _ONE_PER_APPOINTMENT):
                raise ReportExistsError("This consultation already has a report.") from e
            raise

    def find_by_patient_id(self, patient_id: UUID) -> list[MedicalReport]:
        return self._find(ReportModel.patient_id == patient_id)

    def find_by_doctor_id(self, doctor_id: UUID) -> list[MedicalReport]:
        return self._find(ReportModel.doctor_id == doctor_id)
