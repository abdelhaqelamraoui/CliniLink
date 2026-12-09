"""HTTP DTOs. JSON fields are camelCase, like the frontend's types
(lib/api/types.ts).
"""

import uuid
from datetime import date, datetime, time
from decimal import Decimal
from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from app.application.services.doctor_service import DoctorView, SlotCheck
from app.domain.entities.availability import WorkingDay
from app.domain.entities.doctor import Specialty
from app.domain.services.slots import Slot
from app.infrastructure.persistence.models import AbsenceModel, FacilityModel

FacilityType = Literal["CLINIC", "HOSPITAL", "LAB"]
HHMM = r"^([01]\d|2[0-3]):[0-5]\d$"


class Camel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel, populate_by_name=True, serialize_by_alias=True
    )


class FacilityOut(Camel):
    id: uuid.UUID
    name: str
    type: str
    city: str
    address: str

    @classmethod
    def of(cls, f: FacilityModel) -> FacilityOut:
        return cls(id=f.id, name=f.name, type=f.type, city=f.city, address=f.address)


class FacilityIn(Camel):
    model_config = ConfigDict(
        extra="forbid", alias_generator=to_camel, populate_by_name=True
    )
    name: str = Field(min_length=1, max_length=160)
    type: FacilityType
    city: str = Field(min_length=1, max_length=100)
    address: str = Field(min_length=1, max_length=255)


class DoctorOut(Camel):
    id: uuid.UUID
    first_name: str
    last_name: str
    specialty: str
    facility_id: uuid.UUID
    facility_name: str
    city: str
    address: str
    price: float = Field(description="Consultation price, in euros")
    currency: str
    rating: float
    rating_count: int
    languages: list[str]
    bio: str
    next_available: datetime | None
    active: bool
    version: int

    @classmethod
    def of(cls, v: DoctorView) -> DoctorOut:
        d, f = v.doctor, v.facility
        return cls(
            id=d.id,
            first_name=d.first_name,
            last_name=d.last_name,
            specialty=d.specialty,
            facility_id=f.id,
            facility_name=f.name,
            city=f.city,
            address=f.address,
            price=float(d.price),
            currency=d.currency,
            rating=float(d.average_rating),
            rating_count=d.rating_count,
            languages=list(d.languages or []),
            bio=d.bio,
            next_available=v.next_available,
            active=d.active,
            version=d.version,
        )


class DoctorIn(Camel):
    model_config = ConfigDict(
        extra="forbid", alias_generator=to_camel, populate_by_name=True
    )
    id: uuid.UUID = Field(description="The doctor's account id in user-auth-service")
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    specialty: Specialty
    facility_id: uuid.UUID
    price: Decimal = Field(ge=0, le=10000, decimal_places=2)
    languages: list[str] = Field(default_factory=list, max_length=10)
    bio: str = Field(default="", max_length=2000)


class DoctorPatch(Camel):
    """Doctors may change bio and languages; admins may change everything."""

    model_config = ConfigDict(
        extra="forbid", alias_generator=to_camel, populate_by_name=True
    )
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    specialty: Specialty | None = None
    facility_id: uuid.UUID | None = None
    languages: list[str] | None = Field(default=None, max_length=10)
    bio: str | None = Field(default=None, max_length=2000)
    active: bool | None = None
    slot_minutes: int | None = Field(default=None, ge=10, le=120)

    ADMIN_ONLY: ClassVar[frozenset[str]] = frozenset(
        {
            "first_name",
            "last_name",
            "specialty",
            "facility_id",
            "active",
            "slot_minutes",
        }
    )


class PriceIn(Camel):
    price: Decimal = Field(ge=0, le=10000, decimal_places=2)


class PriceOut(Camel):
    price: float
    currency: str


class WorkingDayIO(Camel):
    weekday: int = Field(ge=1, le=7, description="1 = Monday ... 7 = Sunday")
    enabled: bool
    start: str = Field(pattern=HHMM, examples=["09:00"])
    end: str = Field(pattern=HHMM, examples=["17:00"])

    @classmethod
    def of(cls, d: WorkingDay) -> WorkingDayIO:
        return cls(
            weekday=d.weekday,
            enabled=d.enabled,
            start=d.start.strftime("%H:%M"),
            end=d.end.strftime("%H:%M"),
        )

    def to_domain(self) -> WorkingDay:
        return WorkingDay(
            self.weekday,
            self.enabled,
            time.fromisoformat(self.start),
            time.fromisoformat(self.end),
        )


class AbsenceIn(Camel):
    model_config = ConfigDict(
        extra="forbid", alias_generator=to_camel, populate_by_name=True
    )
    from_: date = Field(alias="from")
    to: date
    reason: str = Field(min_length=1, max_length=255)


class AbsenceOut(Camel):
    id: uuid.UUID
    from_: date = Field(alias="from")
    to: date
    reason: str

    @classmethod
    def of(cls, a: AbsenceModel) -> AbsenceOut:
        return cls(id=a.id, from_=a.from_date, to=a.to_date, reason=a.reason)


class SlotOut(Camel):
    start: datetime
    end: datetime
    available: bool

    @classmethod
    def of(cls, s: Slot) -> SlotOut:
        return cls(start=s.start, end=s.end, available=s.available)


class SlotCheckOut(BaseModel):
    """For appointment-service (snake_case, like the event payloads)."""

    doctor_id: uuid.UUID
    appointment_date: date
    start_time: str
    end_time: str
    bookable: bool
    reason: str | None = Field(
        description="Why it cannot be booked, when bookable is false"
    )
    facility_id: uuid.UUID | None
    price: float | None
    currency: str
    doctor_first_name: str
    doctor_last_name: str
    specialty: str
    facility_name: str

    @classmethod
    def of(cls, c: SlotCheck) -> SlotCheckOut:
        return cls(
            doctor_id=c.doctor_id,
            appointment_date=c.day,
            start_time=c.start.strftime("%H:%M"),
            end_time=c.end.strftime("%H:%M"),
            bookable=c.refusal is None,
            reason=c.refusal.value if c.refusal else None,
            facility_id=c.facility_id,
            price=float(c.price) if c.price is not None else None,
            currency=c.currency,
            doctor_first_name=c.doctor_first_name,
            doctor_last_name=c.doctor_last_name,
            specialty=c.specialty,
            facility_name=c.facility_name,
        )
