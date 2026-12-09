"""Use cases of the Doctor & Availability Service (Figure 3.2: DoctorService).

Authorization (who may call what) is decided by the API layer; these methods enforce the
business rules and keep each change in one transaction with the events it publishes."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.application.services.outbox import record_event
from app.config import Settings
from app.domain import errors
from app.domain.entities.absence import Absence
from app.domain.entities.availability import WorkingDay, full_week, validate_week
from app.domain.entities.doctor import Doctor, Specialty, check_price
from app.domain.events.doctor_absence_recorded import DoctorAbsenceRecorded
from app.domain.services.slots import (
    Booking,
    Refusal,
    Slot,
    check_slot,
    compute_slots,
    outside_hours,
)
from app.domain.value_objects.money import Money
from app.infrastructure.persistence.models import (
    AbsenceModel,
    BookedSlotModel,
    DoctorModel,
    FacilityModel,
    WorkingDayModel,
)

NEXT_AVAILABLE_DAYS = 14


@dataclass(frozen=True)
class DoctorView:
    doctor: DoctorModel
    facility: FacilityModel
    next_available: datetime | None


@dataclass(frozen=True)
class SlotCheck:
    doctor_id: uuid.UUID
    day: date
    start: time
    end: time
    refusal: Refusal | None
    facility_id: uuid.UUID | None
    price: Decimal | None
    currency: str
    doctor_first_name: str = ""
    doctor_last_name: str = ""
    specialty: str = ""
    facility_name: str = ""


@dataclass(frozen=True)
class DoctorSearch:
    query: str | None = None
    specialty: Specialty | None = None
    city: str | None = None
    max_price: Decimal | None = None
    min_rating: Decimal | None = None
    include_inactive: bool = False
    limit: int = 100
    offset: int = 0


class DoctorService:
    def __init__(
        self,
        session: Session,
        settings: Settings,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ):
        self.db = session
        self.s = settings
        self.clock = clock

    # ------------------------------------------------------------------ helpers
    def _now(self) -> datetime:
        return self.clock().astimezone(self.s.clinic_tz)

    def _today(self) -> date:
        return self._now().date()

    def _doctor(
        self, doctor_id: uuid.UUID, *, include_inactive: bool = True
    ) -> DoctorModel:
        doctor = self.db.get(DoctorModel, doctor_id)
        if doctor is None or (not doctor.active and not include_inactive):
            raise errors.DoctorNotFound("no such doctor")
        return doctor

    def _facility(self, facility_id: uuid.UUID) -> FacilityModel:
        facility = self.db.get(FacilityModel, facility_id)
        if facility is None:
            raise errors.FacilityNotFound("no such facility")
        return facility

    def _week(self, doctor_id: uuid.UUID) -> list[WorkingDay]:
        rows = self.db.scalars(
            select(WorkingDayModel).where(WorkingDayModel.doctor_id == doctor_id)
        ).all()
        return full_week(
            [WorkingDay(r.weekday, r.enabled, r.start_time, r.end_time) for r in rows]
        )

    def _absences(
        self, doctor_id: uuid.UUID, since: date | None = None
    ) -> list[AbsenceModel]:
        q = select(AbsenceModel).where(AbsenceModel.doctor_id == doctor_id)
        if since:
            q = q.where(AbsenceModel.to_date >= since)
        return list(self.db.scalars(q.order_by(AbsenceModel.from_date)).all())

    def _bookings(
        self, doctor_id: uuid.UUID, first: date, last: date
    ) -> list[tuple[uuid.UUID, Booking]]:
        rows = self.db.scalars(
            select(BookedSlotModel).where(
                BookedSlotModel.doctor_id == doctor_id,
                BookedSlotModel.status == "BOOKED",
                BookedSlotModel.slot_date >= first,
                BookedSlotModel.slot_date <= last,
            )
        ).all()
        return [
            (r.appointment_id, Booking(r.slot_date, r.start_time, r.end_time))
            for r in rows
        ]

    @staticmethod
    def _absence(row: AbsenceModel) -> Absence:
        return Absence(row.id, row.from_date, row.to_date, row.reason)

    def _bump(self, doctor: DoctorModel) -> None:
        doctor.version += 1
        doctor.updated_at = datetime.now(UTC)

    # --------------------------------------------------------------- facilities
    def list_facilities(self) -> list[FacilityModel]:
        return list(
            self.db.scalars(
                select(FacilityModel).order_by(FacilityModel.city, FacilityModel.name)
            ).all()
        )

    def get_facility(self, facility_id: uuid.UUID) -> FacilityModel:
        return self._facility(facility_id)

    def create_facility(
        self, *, name: str, type_: str, city: str, address: str
    ) -> FacilityModel:
        facility = FacilityModel(
            id=uuid.uuid4(),
            name=name.strip(),
            type=type_,
            city=city.strip(),
            address=address.strip(),
        )
        self.db.add(facility)
        self.db.commit()
        return facility

    # ------------------------------------------------------------------ doctors
    def search(self, criteria: DoctorSearch) -> list[DoctorView]:
        q = select(DoctorModel, FacilityModel).join(
            FacilityModel, DoctorModel.facility_id == FacilityModel.id
        )
        if not criteria.include_inactive:
            q = q.where(DoctorModel.active.is_(True))
        if criteria.specialty:
            q = q.where(DoctorModel.specialty == criteria.specialty.value)
        if criteria.city:
            q = q.where(func.lower(FacilityModel.city) == criteria.city.strip().lower())
        if criteria.max_price is not None:
            q = q.where(DoctorModel.price <= criteria.max_price)
        if criteria.min_rating is not None:
            q = q.where(DoctorModel.average_rating >= criteria.min_rating)
        if criteria.query and (text := criteria.query.strip().lower()):
            like = f"%{text}%"
            q = q.where(
                func.lower(DoctorModel.first_name + " " + DoctorModel.last_name).like(
                    like
                )
                | func.lower(FacilityModel.name).like(like)
            )
        q = (
            q.order_by(DoctorModel.last_name, DoctorModel.first_name)
            .limit(criteria.limit)
            .offset(criteria.offset)
        )
        return [
            DoctorView(d, f, self.next_available(d))
            for d, f in self.db.execute(q).all()
        ]

    def get(
        self, doctor_id: uuid.UUID, *, include_inactive: bool = False
    ) -> DoctorView:
        doctor = self._doctor(doctor_id, include_inactive=include_inactive)
        return DoctorView(
            doctor, self._facility(doctor.facility_id), self.next_available(doctor)
        )

    def cities(self) -> list[str]:
        q = (
            select(FacilityModel.city)
            .join(DoctorModel, DoctorModel.facility_id == FacilityModel.id)
            .where(DoctorModel.active.is_(True))
            .distinct()
            .order_by(FacilityModel.city)
        )
        return list(self.db.scalars(q).all())

    def create_doctor(
        self,
        *,
        doctor_id: uuid.UUID,
        first_name: str,
        last_name: str,
        specialty: Specialty,
        facility_id: uuid.UUID,
        price: Decimal,
        languages: list[str],
        bio: str,
    ) -> DoctorView:
        if self.db.get(DoctorModel, doctor_id) is not None:
            raise errors.DoctorAlreadyExists(
                "this account already has a doctor profile"
            )
        facility = self._facility(facility_id)
        try:
            entity = Doctor(
                doctor_id,
                first_name.strip(),
                last_name.strip(),
                specialty,
                facility_id,
                Money(price),
                languages=languages,
                bio=bio,
            )
        except ValueError as e:
            raise errors.InvalidInput(str(e)) from e
        doctor = DoctorModel(
            id=entity.id,
            first_name=entity.first_name,
            last_name=entity.last_name,
            specialty=entity.specialty.value,
            facility_id=facility.id,
            price=entity.consultation_price.amount,
            currency="EUR",
            average_rating=Decimal("0"),
            rating_count=0,
            completed_visits=0,
            languages=entity.languages,
            bio=entity.bio,
            slot_minutes=self.s.default_slot_minutes,
            active=True,
            version=1,
        )
        self.db.add(doctor)
        self.db.commit()
        return DoctorView(doctor, facility, None)

    def update_doctor(self, doctor_id: uuid.UUID, changes: dict) -> DoctorView:
        doctor = self._doctor(doctor_id)
        if "facility_id" in changes:
            self._facility(changes["facility_id"])
        for name in (
            "first_name",
            "last_name",
            "bio",
            "languages",
            "active",
            "facility_id",
            "slot_minutes",
        ):
            if name in changes:
                setattr(doctor, name, changes[name])
        if "specialty" in changes:
            doctor.specialty = Specialty(changes["specialty"]).value
        self._bump(doctor)
        self.db.commit()
        return self.get(doctor_id, include_inactive=True)

    def set_price(self, doctor_id: uuid.UUID, price: Decimal) -> DoctorModel:
        doctor = self._doctor(doctor_id)
        try:
            money = Money(price)
            check_price(money)
        except (TypeError, ValueError) as e:
            raise errors.InvalidInput(str(e)) from e
        doctor.price = money.amount
        self._bump(doctor)
        self.db.commit()
        return doctor

    # -------------------------------------------------------------- working hours
    def working_hours(self, doctor_id: uuid.UUID) -> list[WorkingDay]:
        self._doctor(doctor_id)
        return self._week(doctor_id)

    def set_working_hours(
        self, doctor_id: uuid.UUID, days: list[WorkingDay]
    ) -> list[WorkingDay]:
        """Replace the weekly hours. Refused (409) while a booked appointment would
        fall outside them: staff move or cancel it first through
        appointment-service.
        """
        doctor = self._doctor(doctor_id)
        try:
            validate_week(days)
        except ValueError as e:
            raise errors.InvalidInput(str(e)) from e
        week = full_week(days)
        today = self._today()
        upcoming = self._bookings(doctor_id, today, today + timedelta(days=3650))
        stranded = {b for b in outside_hours(week, [b for _, b in upcoming])}
        conflicting = sorted(
            str(appointment_id) for appointment_id, b in upcoming if b in stranded
        )
        if conflicting:
            raise errors.WorkingHoursConflict(
                "booked appointments fall outside the new working hours; "
                "move or cancel them first",
                conflicting_appointments=conflicting,
            )
        self.db.execute(
            delete(WorkingDayModel).where(WorkingDayModel.doctor_id == doctor_id)
        )
        for d in week:
            self.db.add(
                WorkingDayModel(
                    doctor_id=doctor_id,
                    weekday=d.weekday,
                    enabled=d.enabled,
                    start_time=d.start,
                    end_time=d.end,
                )
            )
        self._bump(doctor)
        self.db.commit()
        return week

    # ----------------------------------------------------------------- absences
    def absences(self, doctor_id: uuid.UUID) -> list[AbsenceModel]:
        self._doctor(doctor_id)
        return self._absences(doctor_id)

    def add_absence(
        self,
        doctor_id: uuid.UUID,
        *,
        from_date: date,
        to_date: date,
        reason: str,
        correlation_id: str | None,
    ) -> AbsenceModel:
        """Record an absence and publish doctor.absence_recorded in the same
        transaction. appointment-service reacts by cancelling the appointments in
        the range.
        """
        self._doctor(doctor_id)
        try:
            absence = Absence(uuid.uuid4(), from_date, to_date, reason)
        except ValueError as e:
            raise errors.InvalidInput(str(e)) from e
        if absence.from_date < self._today():
            raise errors.InvalidInput("an absence cannot start in the past")
        if any(
            self._absence(a).overlaps(absence)
            for a in self._absences(doctor_id, since=from_date)
        ):
            raise errors.AbsenceOverlap("this absence overlaps another one")
        row = AbsenceModel(
            id=absence.id,
            doctor_id=doctor_id,
            from_date=absence.from_date,
            to_date=absence.to_date,
            reason=absence.reason,
        )
        self.db.add(row)
        event = DoctorAbsenceRecorded(
            doctor_id, absence.id, absence.from_date, absence.to_date, absence.reason
        )
        record_event(
            self.db,
            routing_key=event.ROUTING_KEY,
            event_type=event.EVENT_TYPE,
            aggregate_id=absence.id,
            aggregate_version=1,
            payload=event.payload(),
            correlation_id=correlation_id,
        )
        self.db.commit()
        return row

    def delete_absence(self, doctor_id: uuid.UUID, absence_id: uuid.UUID) -> None:
        """Remove an absence: its days become bookable again. Appointments already
        cancelled because of it stay cancelled. No event: no service needs to
        know.
        """
        row = self.db.get(AbsenceModel, absence_id)
        if row is None or row.doctor_id != doctor_id:
            raise errors.AbsenceNotFound("no such absence for this doctor")
        self.db.delete(row)
        self.db.commit()

    # -------------------------------------------------------------------- slots
    def slots(
        self, doctor_id: uuid.UUID, first_day: date | None, days: int
    ) -> list[Slot]:
        doctor = self._doctor(doctor_id, include_inactive=False)
        return self._slots(
            doctor, first_day or self._today(), min(max(days, 1), self.s.max_slot_days)
        )

    def _slots(self, doctor: DoctorModel, first_day: date, days: int) -> list[Slot]:
        last_day = first_day + timedelta(days=days - 1)
        return compute_slots(
            week=self._week(doctor.id),
            absences=[
                self._absence(a) for a in self._absences(doctor.id, since=first_day)
            ],
            bookings=[b for _, b in self._bookings(doctor.id, first_day, last_day)],
            first_day=first_day,
            days=days,
            slot_minutes=doctor.slot_minutes,
            now=self._now(),
            tz=self.s.clinic_tz,
        )

    def next_available(self, doctor: DoctorModel) -> datetime | None:
        if not doctor.active:
            return None
        return next(
            (
                s.start
                for s in self._slots(doctor, self._today(), NEXT_AVAILABLE_DAYS)
                if s.available
            ),
            None,
        )

    def check_slot(self, doctor_id: uuid.UUID, day: date, start: time) -> SlotCheck:
        """For appointment-service, before it books: is this slot inside the doctor's
        schedule?
        """
        doctor = self.db.get(DoctorModel, doctor_id)
        if doctor is None:
            raise errors.DoctorNotFound("no such doctor")
        refusal = check_slot(
            active=doctor.active,
            week=self._week(doctor_id),
            absences=[self._absence(a) for a in self._absences(doctor_id, since=day)],
            day=day,
            start=start,
            slot_minutes=doctor.slot_minutes,
            now=self._now(),
            tz=self.s.clinic_tz,
        )
        end = (
            datetime.combine(day, start) + timedelta(minutes=doctor.slot_minutes)
        ).time()
        facility = self.db.get(FacilityModel, doctor.facility_id)
        return SlotCheck(
            doctor_id,
            day,
            start,
            end,
            refusal,
            doctor.facility_id,
            doctor.price,
            doctor.currency,
            doctor.first_name,
            doctor.last_name,
            doctor.specialty,
            facility.name if facility else "",
        )
