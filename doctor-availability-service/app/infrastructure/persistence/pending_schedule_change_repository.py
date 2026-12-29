from datetime import UTC
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.application.ports.pending_schedule_change_repository import (
    PendingScheduleChangeRepository,
)
from app.domain.entities.availability import Availability, DayOfWeek
from app.domain.entities.pending_schedule_change import (
    PendingScheduleChange,
    ScheduleChangeStatus,
)
from app.infrastructure.persistence.models import (
    AvailabilityRuleModel,
    PendingScheduleChangeModel,
)


class SqlAlchemyPendingScheduleChangeRepository(PendingScheduleChangeRepository):
    """SQLAlchemy implementation of the pending schedule-change repository."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_operation_id(
        self,
        operation_id: UUID,
    ) -> PendingScheduleChange | None:
        statement = (
            select(PendingScheduleChangeModel)
            .options(selectinload(PendingScheduleChangeModel.proposed_rules))
            .where(PendingScheduleChangeModel.operation_id == operation_id)
        )
        model = self.session.scalar(statement)
        return self._to_entity(model) if model is not None else None

    def get_pending_by_doctor(
        self,
        doctor_id: UUID,
    ) -> PendingScheduleChange | None:
        statement = (
            select(PendingScheduleChangeModel)
            .options(selectinload(PendingScheduleChangeModel.proposed_rules))
            .where(
                PendingScheduleChangeModel.doctor_id == doctor_id,
                PendingScheduleChangeModel.status
                != ScheduleChangeStatus.ACTIVATED.value,
            )
            .order_by(PendingScheduleChangeModel.effective_from.desc())
            .limit(1)
        )
        model = self.session.scalar(statement)
        return self._to_entity(model) if model is not None else None

    def save(self, change: PendingScheduleChange) -> None:
        model = self._to_model(change)
        try:
            self.session.add(model)
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise

    def update(self, change: PendingScheduleChange) -> None:
        model = self.session.get(
            PendingScheduleChangeModel,
            change.operation_id,
        )
        if model is None:
            raise LookupError("pending schedule change not found")

        model.effective_from = change.effective_from
        model.doctor_timezone = change.doctor_timezone
        model.status = change.status.value
        model.proposed_rules.clear()
        self.session.flush()
        model.proposed_rules.extend(
            self._to_rule_model(change, rule) for rule in change.proposed_rules
        )

        try:
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise

    @staticmethod
    def _to_rule_model(
        change: PendingScheduleChange,
        rule: Availability,
    ) -> AvailabilityRuleModel:
        return AvailabilityRuleModel(
            id=rule.id,
            doctor_id=change.doctor_id,
            pending_operation_id=change.operation_id,
            day=rule.day.value,
            start_time=rule.start_time,
            end_time=rule.end_time,
            slot_duration=rule.slot_duration,
        )

    @classmethod
    def _to_model(
        cls,
        change: PendingScheduleChange,
    ) -> PendingScheduleChangeModel:
        return PendingScheduleChangeModel(
            operation_id=change.operation_id,
            doctor_id=change.doctor_id,
            effective_from=change.effective_from,
            doctor_timezone=change.doctor_timezone,
            status=change.status.value,
            proposed_rules=[
                cls._to_rule_model(change, rule) for rule in change.proposed_rules
            ],
        )

    @staticmethod
    def _to_entity(
        model: PendingScheduleChangeModel,
    ) -> PendingScheduleChange:
        effective_from = model.effective_from
        if effective_from.tzinfo is None:
            effective_from = effective_from.replace(tzinfo=UTC)

        return PendingScheduleChange(
            operation_id=model.operation_id,
            doctor_id=model.doctor_id,
            effective_from=effective_from,
            doctor_timezone=model.doctor_timezone,
            proposed_rules=tuple(
                Availability(
                    id=rule.id,
                    day=DayOfWeek(rule.day),
                    start_time=rule.start_time,
                    end_time=rule.end_time,
                    slot_duration=rule.slot_duration,
                )
                for rule in model.proposed_rules
            ),
            status=ScheduleChangeStatus(model.status),
        )
