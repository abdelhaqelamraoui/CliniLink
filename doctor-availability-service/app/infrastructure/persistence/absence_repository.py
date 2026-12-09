from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.ports.absence_repository import AbsenceRepository
from app.domain.entities.absence import Absence
from app.domain.events.doctor_absence_recorded import DoctorAbsenceRecorded
from app.infrastructure.persistence.models import AbsenceModel, OutboxEventModel


class SqlAlchemyAbsenceRepository(AbsenceRepository):
    """SQLAlchemy implementation of the absence repository."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_id(self, doctor_id: UUID, absence_id: UUID) -> Absence | None:
        statement = select(AbsenceModel).where(
            AbsenceModel.doctor_id == doctor_id,
            AbsenceModel.id == absence_id,
        )
        model = self.session.scalar(statement)
        return self._to_entity(model) if model is not None else None

    def list_by_doctor(self, doctor_id: UUID) -> list[Absence]:
        statement = (
            select(AbsenceModel)
            .where(AbsenceModel.doctor_id == doctor_id)
            .order_by(AbsenceModel.start_date)
        )
        models = self.session.scalars(statement).all()
        return [self._to_entity(model) for model in models]

    def save(self, doctor_id: UUID, absence: Absence) -> None:
        model = AbsenceModel(
            id=absence.id,
            doctor_id=doctor_id,
            start_date=absence.start_date,
            end_date=absence.end_date,
            reason=absence.reason,
        )
        try:
            self.session.add(model)
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise

    def record_with_event(
        self,
        doctor_id: UUID,
        absence: Absence,
        event: DoctorAbsenceRecorded,
        correlation_id: UUID,
    ) -> None:
        occurred_at = datetime.now(UTC)

        absence_model = AbsenceModel(
            id=absence.id,
            doctor_id=doctor_id,
            start_date=absence.start_date,
            end_date=absence.end_date,
            reason=absence.reason,
        )

        outbox_model = OutboxEventModel(
            event_id=uuid4(),
            event_type="DoctorAbsenceRecorded",
            event_version=1,
            aggregate_id=event.absence_id,
            aggregate_version=1,
            occurred_at=occurred_at,
            correlation_id=correlation_id,
            producer="doctor-availability-service",
            routing_key="doctor.absence_recorded",
            payload={
                "doctor_id": str(event.doctor_id),
                "absence_id": str(event.absence_id),
                "start_date": event.start_date.isoformat(),
                "end_date": event.end_date.isoformat(),
                "reason": event.reason,
            },
            status="PENDING",
            attempts=0,
            created_at=occurred_at,
            published_at=None,
            last_error=None,
        )

        try:
            self.session.add_all([absence_model, outbox_model])
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise

    @staticmethod
    def _to_entity(model: AbsenceModel) -> Absence:
        return Absence(
            id=model.id,
            start_date=model.start_date,
            end_date=model.end_date,
            reason=model.reason,
        )
