from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.application.exceptions.appointment_exceptions import (
    IdempotencyKeyReusedError,
    SlotTakenError,
)
from app.domain.entities.appointment import Appointment
from app.domain.enums.appointment_status import ACTIVE_STATUSES, AppointmentStatus
from app.domain.repositories.appointment_repository import AppointmentRepository
from app.domain.value_objects.money import Money
from app.infrastructure.persistence.appointment_model import AppointmentModel

ACTIVE = [s.value for s in ACTIVE_STATUSES]

SLOT_TAKEN = "Another patient booked this slot a moment ago."
# PostgreSQL: two overlapping bookings written at the same moment can wait for each
# other until the server cancels one of them with this code.
DEADLOCK = "40P01"

# Fields copied as they are between the entity and the row.
_PLAIN = (
    "patient_id",
    "doctor_id",
    "facility_id",
    "patient_name",
    "doctor_name",
    "specialty",
    "facility_name",
    "reason",
    "cancellation_reason",
    "cancelled_by",
    "absence_id",
)


def _utc(value: datetime | None) -> datetime | None:
    """Stored and compared in UTC (SQLite keeps no offset; PostgreSQL does not care)."""
    if value is None:
        return None
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


class SqlAlchemyAppointmentRepository(AppointmentRepository):
    """SQLAlchemy implementation of the appointment repository."""

    def __init__(self, session: Session) -> None:
        self.session = session

    # ------------------------------------------------------------------ mapping
    @staticmethod
    def _to_domain(model: AppointmentModel) -> Appointment:
        return Appointment.reconstitute(
            id=model.id,
            start_at=_utc(model.start_at),
            end_at=_utc(model.end_at),
            price=Money(
                amount=Decimal(model.price_amount), currency=model.price_currency
            ),
            status=AppointmentStatus(model.status),
            version=model.version,
            checked_in_at=_utc(model.checked_in_at),
            **{name: getattr(model, name) for name in _PLAIN},
        )

    @staticmethod
    def _write(model: AppointmentModel, appointment: Appointment) -> None:
        for name in _PLAIN:
            setattr(model, name, getattr(appointment, name))
        model.start_at = _utc(appointment.start_at)
        model.end_at = _utc(appointment.end_at)
        model.price_amount = appointment.price.amount
        model.price_currency = appointment.price.currency
        model.status = appointment.status.value
        model.checked_in_at = _utc(appointment.checked_in_at)
        model.version = appointment.version

    def _flush(self) -> None:
        try:
            self.session.flush()
        except IntegrityError as e:
            message = str(e.orig).lower()
            if "idempotency" in message:
                raise IdempotencyKeyReusedError(
                    "This Idempotency-Key was already used."
                ) from e
            if (
                "uq_appointments_active_slot" in message
                or "ex_appointments_active_overlap" in message
                or "start_at" in message
            ):
                raise SlotTakenError(SLOT_TAKEN) from e
            raise
        except OperationalError as e:
            if getattr(e.orig, "sqlstate", None) == DEADLOCK:
                raise SlotTakenError(SLOT_TAKEN) from e
            raise

    def _all(self, statement: Select) -> list[Appointment]:
        return [self._to_domain(m) for m in self.session.scalars(statement).all()]

    # ------------------------------------------------------------------- writes
    def add(self, appointment: Appointment, idempotency_key: str | None = None) -> None:
        model = AppointmentModel(id=appointment.id, idempotency_key=idempotency_key)
        self._write(model, appointment)
        self.session.add(model)
        self._flush()

    def save(self, appointment: Appointment) -> None:
        model = self.session.get(AppointmentModel, appointment.id)
        if model is None:
            self.add(appointment)
            return
        self._write(model, appointment)
        self._flush()

    # -------------------------------------------------------------------- reads
    def get_by_id(
        self, appointment_id: UUID, *, for_update: bool = False
    ) -> Appointment | None:
        statement = select(AppointmentModel).where(
            AppointmentModel.id == appointment_id
        )
        if for_update:
            statement = statement.with_for_update().execution_options(
                populate_existing=True
            )
        model = self.session.scalars(statement).first()
        return None if model is None else self._to_domain(model)

    def get_by_idempotency_key(self, patient_id: UUID, key: str) -> Appointment | None:
        model = self.session.scalars(
            select(AppointmentModel).where(
                AppointmentModel.patient_id == patient_id,
                AppointmentModel.idempotency_key == key,
            )
        ).first()
        return None if model is None else self._to_domain(model)

    def find_by_patient_id(self, patient_id: UUID) -> list[Appointment]:
        return self._all(
            select(AppointmentModel)
            .where(AppointmentModel.patient_id == patient_id)
            .order_by(AppointmentModel.start_at.desc())
        )

    def find_by_doctor_between(
        self, doctor_id: UUID, start: datetime, end: datetime
    ) -> list[Appointment]:
        return self._all(
            select(AppointmentModel)
            .where(
                AppointmentModel.doctor_id == doctor_id,
                AppointmentModel.start_at >= _utc(start),
                AppointmentModel.start_at < _utc(end),
            )
            .order_by(AppointmentModel.start_at)
        )

    def count_by_status_between(self, start: datetime, end: datetime) -> dict[str, int]:
        rows = self.session.execute(
            select(AppointmentModel.status, func.count())
            .where(
                AppointmentModel.start_at >= _utc(start),
                AppointmentModel.start_at < _utc(end),
            )
            .group_by(AppointmentModel.status)
        ).all()
        return {str(getattr(status, "value", status)): count for status, count in rows}

    def find_active_for_doctor_between(
        self, doctor_id: UUID, start: datetime, end: datetime
    ) -> list[Appointment]:
        return self._all(
            select(AppointmentModel)
            .where(
                AppointmentModel.doctor_id == doctor_id,
                AppointmentModel.status.in_(ACTIVE),
                AppointmentModel.start_at >= _utc(start),
                AppointmentModel.start_at < _utc(end),
            )
            .order_by(AppointmentModel.start_at)
        )

    def find_late_candidates(self, now: datetime) -> list[Appointment]:
        return self._all(
            select(AppointmentModel)
            .where(
                AppointmentModel.status == AppointmentStatus.CONFIRMED.value,
                AppointmentModel.start_at < _utc(now),
            )
            .order_by(AppointmentModel.start_at)
        )

    def find_unfinished_candidates(self, before: datetime) -> list[Appointment]:
        return self._all(
            select(AppointmentModel)
            .where(
                AppointmentModel.status == AppointmentStatus.CHECKED_IN.value,
                AppointmentModel.end_at < _utc(before),
            )
            .order_by(AppointmentModel.start_at)
        )
