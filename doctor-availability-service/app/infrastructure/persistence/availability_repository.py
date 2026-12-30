from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.application.ports.availability_repository import AvailabilityRepository
from app.domain.entities.availability import Availability, DayOfWeek
from app.domain.entities.schedule_version import ScheduleVersion
from app.infrastructure.persistence.models import (
    AvailabilityRuleModel,
    ScheduleVersionModel,
)


class SqlAlchemyAvailabilityRepository(AvailabilityRepository):
    """SQLAlchemy implementation of the availability repository."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_id(
        self,
        doctor_id: UUID,
        availability_id: UUID,
    ) -> Availability | None:
        statement = select(AvailabilityRuleModel).where(
            AvailabilityRuleModel.doctor_id == doctor_id,
            AvailabilityRuleModel.id == availability_id,
            AvailabilityRuleModel.pending_operation_id.is_(None),
        )
        model = self.session.scalar(statement)
        return self._to_availability(model) if model is not None else None

    def list_by_doctor(self, doctor_id: UUID) -> list[Availability]:
        statement = (
            select(AvailabilityRuleModel)
            .where(
                AvailabilityRuleModel.doctor_id == doctor_id,
                AvailabilityRuleModel.pending_operation_id.is_(None),
            )
            .order_by(
                AvailabilityRuleModel.day,
                AvailabilityRuleModel.start_time,
            )
        )
        models = self.session.scalars(statement).all()
        return [self._to_availability(model) for model in models]

    def save(self, doctor_id: UUID, availability: Availability) -> None:
        model = AvailabilityRuleModel(
            id=availability.id,
            doctor_id=doctor_id,
            day=availability.day.value,
            start_time=availability.start_time,
            end_time=availability.end_time,
            slot_duration=availability.slot_duration,
        )
        try:
            self.session.add(model)
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise

    def get_schedule_for(
        self,
        doctor_id: UUID,
        at: datetime,
    ) -> ScheduleVersion | None:
        statement = (
            select(ScheduleVersionModel)
            .options(selectinload(ScheduleVersionModel.rules))
            .where(
                ScheduleVersionModel.doctor_id == doctor_id,
                ScheduleVersionModel.effective_from <= at,
            )
            .order_by(ScheduleVersionModel.effective_from.desc())
            .limit(1)
        )
        model = self.session.scalar(statement)
        return self._to_schedule_version(model) if model is not None else None

    def list_versions(self, doctor_id: UUID) -> list[ScheduleVersion]:
        statement = (
            select(ScheduleVersionModel)
            .options(selectinload(ScheduleVersionModel.rules))
            .where(ScheduleVersionModel.doctor_id == doctor_id)
            .order_by(ScheduleVersionModel.effective_from)
        )
        models = self.session.scalars(statement).all()
        return [self._to_schedule_version(model) for model in models]

    def activate_version(
        self,
        version: ScheduleVersion,
        *,
        commit: bool = True,
    ) -> None:
        existing_id = self.session.get(ScheduleVersionModel, version.id)
        if existing_id is not None:
            raise ValueError("schedule version already exists")

        existing_date = self.session.scalar(
            select(ScheduleVersionModel.id).where(
                ScheduleVersionModel.doctor_id == version.doctor_id,
                ScheduleVersionModel.effective_from == version.effective_from,
            )
        )
        if existing_date is not None:
            raise ValueError("schedule version already exists for this date")

        model = ScheduleVersionModel(
            id=version.id,
            doctor_id=version.doctor_id,
            effective_from=version.effective_from,
            doctor_timezone=version.doctor_timezone,
            rules=[
                AvailabilityRuleModel(
                    id=rule.id,
                    doctor_id=version.doctor_id,
                    day=rule.day.value,
                    start_time=rule.start_time,
                    end_time=rule.end_time,
                    slot_duration=rule.slot_duration,
                )
                for rule in version.rules
            ],
        )

        try:
            self.session.add(model)
            if commit:
                self.session.commit()
        except Exception:
            self.session.rollback()
            raise

    @staticmethod
    def _to_availability(model: AvailabilityRuleModel) -> Availability:
        return Availability(
            id=model.id,
            day=DayOfWeek(model.day),
            start_time=model.start_time,
            end_time=model.end_time,
            slot_duration=model.slot_duration,
        )

    @classmethod
    def _to_schedule_version(
        cls,
        model: ScheduleVersionModel,
    ) -> ScheduleVersion:
        effective_from = model.effective_from
        if effective_from.tzinfo is None:
            effective_from = effective_from.replace(tzinfo=UTC)

        return ScheduleVersion(
            id=model.id,
            doctor_id=model.doctor_id,
            effective_from=effective_from,
            doctor_timezone=model.doctor_timezone,
            rules=tuple(cls._to_availability(rule) for rule in model.rules),
        )
