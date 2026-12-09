
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domain.entities.appointment import Appointment
from app.domain.enums.appointment_status import AppointmentStatus
from app.domain.repositories.appointment_repository import AppointmentRepository
from app.domain.value_objects.money import Money
from app.infrastructure.persistence.appointment_model import AppointmentModel
from app.infrastructure.persistence.postgres_error_translator import (
    raise_if_appointment_slot_conflict,
)


class SqlAlchemyAppointmentRepository(AppointmentRepository):
    """SQLAlchemy implementation of the appointment repository."""

    def __init__(self, session: Session) -> None:
        self.session = session

    @staticmethod
    def _ensure_timezone(
        value: datetime | None,
    ) -> datetime | None:
        if value is None:
            return None

        if value.tzinfo is None or value.utcoffset() is None:
            return value.replace(tzinfo=timezone.utc)

        return value

    @staticmethod
    def _to_domain(model: AppointmentModel) -> Appointment:
        price = None

        if model.price_amount is not None:
            price = Money(
                amount=Decimal(model.price_amount),
                currency=model.price_currency,
            )

        return Appointment.reconstitute(
            id=model.id,
            patient_id=model.patient_id,
            doctor_id=model.doctor_id,
            facility_id=model.facility_id,
            start_at=SqlAlchemyAppointmentRepository._ensure_timezone(
                model.start_at
            ),
            end_at=SqlAlchemyAppointmentRepository._ensure_timezone(
                model.end_at
            ),
            price=price,
            status=AppointmentStatus(model.status),
            version=model.version,
            checked_in_at=SqlAlchemyAppointmentRepository._ensure_timezone(
                model.checked_in_at
            ),
            cancellation_reason=model.cancellation_reason,
            cancelled_by=model.cancelled_by,
        )

    @staticmethod
    def _to_model(appointment: Appointment) -> AppointmentModel:
        price_amount = None
        price_currency = None

        if appointment.price is not None:
            price_amount = appointment.price.amount
            price_currency = appointment.price.currency

        return AppointmentModel(
            id=appointment.id,
            patient_id=appointment.patient_id,
            doctor_id=appointment.doctor_id,
            facility_id=appointment.facility_id,
            start_at=appointment.start_at,
            end_at=appointment.end_at,
            price_amount=price_amount,
            price_currency=price_currency,
            status=appointment.status.value,
            checked_in_at=appointment.checked_in_at,
            cancellation_reason=appointment.cancellation_reason,
            cancelled_by=appointment.cancelled_by,
            version=appointment.version,
        )

    @staticmethod
    def _validate_period(
        start_at: datetime,
        end_at: datetime,
    ) -> None:
        if (
            start_at.tzinfo is None
            or start_at.utcoffset() is None
            or end_at.tzinfo is None
            or end_at.utcoffset() is None
        ):
            raise ValueError("Period datetimes must be timezone-aware")

        if start_at >= end_at:
            raise ValueError("Period start must be earlier than period end")

    def get_by_id(self, appointment_id: UUID) -> Appointment | None:
        model = self.session.get(AppointmentModel, appointment_id)

        if model is None:
            return None

        return self._to_domain(model)

    def save(self, appointment: Appointment) -> None:
        model = self.session.get(AppointmentModel, appointment.id)

        if model is None:
            model = self._to_model(appointment)
            self.session.add(model)
        else:
            model.patient_id = appointment.patient_id
            model.doctor_id = appointment.doctor_id
            model.facility_id = appointment.facility_id
            model.start_at = appointment.start_at
            model.end_at = appointment.end_at

            if appointment.price is None:
                model.price_amount = None
                model.price_currency = None
            else:
                model.price_amount = appointment.price.amount
                model.price_currency = appointment.price.currency

            model.status = appointment.status.value
            model.checked_in_at = appointment.checked_in_at
            model.cancellation_reason = appointment.cancellation_reason
            model.cancelled_by = appointment.cancelled_by
            model.version = appointment.version

        try:
            self.session.flush()
        except IntegrityError as error:
            raise_if_appointment_slot_conflict(error)
            raise

    def find_by_patient_id(
        self,
        patient_id: UUID,
    ) -> list[Appointment]:
        statement = (
            select(AppointmentModel)
            .where(AppointmentModel.patient_id == patient_id)
            .order_by(AppointmentModel.start_at.desc())
        )

        models = self.session.scalars(statement).all()

        return [self._to_domain(model) for model in models]

    def find_by_doctor_and_date(
        self,
        doctor_id: UUID,
        appointment_date: date,
        timezone_name: str,
    ) -> list[Appointment]:
        try:
            doctor_timezone = ZoneInfo(timezone_name)
        except (ZoneInfoNotFoundError, ValueError) as error:
            raise ValueError(
                f"Invalid doctor timezone: {timezone_name}"
            ) from error

        local_start = datetime.combine(
            appointment_date,
            time.min,
            tzinfo=doctor_timezone,
        )
        local_end = datetime.combine(
            appointment_date + timedelta(days=1),
            time.min,
            tzinfo=doctor_timezone,
        )

        start_utc = local_start.astimezone(timezone.utc)
        end_utc = local_end.astimezone(timezone.utc)

        statement = (
            select(AppointmentModel)
            .where(
                AppointmentModel.doctor_id == doctor_id,
                AppointmentModel.start_at >= start_utc,
                AppointmentModel.start_at < end_utc,
            )
            .order_by(AppointmentModel.start_at.asc())
        )

        models = self.session.scalars(statement).all()

        return [self._to_domain(model) for model in models]

    def find_expiration_candidates(
        self,
        now: datetime,
    ) -> list[Appointment]:
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("Current time must be timezone-aware")

        statement = (
            select(AppointmentModel)
            .where(
                AppointmentModel.status == AppointmentStatus.RESERVED.value,
                AppointmentModel.checked_in_at.is_(None),
                AppointmentModel.start_at < now,
            )
            .order_by(AppointmentModel.start_at.asc())
        )

        models = self.session.scalars(statement).all()

        return [self._to_domain(model) for model in models]

    def find_reserved_overlapping_period(
        self,
        doctor_id: UUID,
        start_at: datetime,
        end_at: datetime,
    ) -> list[Appointment]:
        self._validate_period(start_at, end_at)

        statement = (
            select(AppointmentModel)
            .where(
                AppointmentModel.doctor_id == doctor_id,
                AppointmentModel.status == AppointmentStatus.RESERVED.value,
                AppointmentModel.start_at < end_at,
                AppointmentModel.end_at > start_at,
            )
            .order_by(AppointmentModel.start_at.asc())
        )

        models = self.session.scalars(statement).all()

        return [self._to_domain(model) for model in models]
