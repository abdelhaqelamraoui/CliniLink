"""REST API under /api/v1 (reached through the API gateway) and /internal/v1 (other
services).
"""

import uuid
from datetime import date, time
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Response
from sqlalchemy.orm import Session

from app.application.services.doctor_service import DoctorSearch, DoctorService
from app.config import get_settings
from app.domain import errors
from app.domain.entities.doctor import Specialty
from app.infrastructure.persistence.database import get_db
from app.presentation.api.auth import (
    Principal,
    admin_principal,
    current_principal,
    internal_caller,
    optional_principal,
    require_manage,
)
from app.presentation.api.schemas import (
    AbsenceIn,
    AbsenceOut,
    DoctorIn,
    DoctorOut,
    DoctorPatch,
    FacilityIn,
    FacilityOut,
    PriceIn,
    PriceOut,
    SlotCheckOut,
    SlotOut,
    WorkingDayIO,
)

api = APIRouter(prefix="/api/v1")
internal = APIRouter(
    prefix="/internal/v1",
    tags=["internal (service to service)"],
    dependencies=[Depends(internal_caller)],
)


def service(db: Annotated[Session, Depends(get_db)]) -> DoctorService:
    return DoctorService(db, get_settings())


Service = Annotated[DoctorService, Depends(service)]
User = Annotated[Principal, Depends(current_principal)]
MaybeUser = Annotated[Principal | None, Depends(optional_principal)]
Admin = Annotated[Principal, Depends(admin_principal)]
CorrelationId = Annotated[str | None, Header(alias="X-Correlation-ID")]


# ------------------------------------------------------------------ facilities


@api.get("/facilities", response_model=list[FacilityOut], tags=["facilities"])
def list_facilities(svc: Service):
    return [FacilityOut.of(f) for f in svc.list_facilities()]


@api.get("/facilities/{facility_id}", response_model=FacilityOut, tags=["facilities"])
def get_facility(facility_id: uuid.UUID, svc: Service):
    return FacilityOut.of(svc.get_facility(facility_id))


@api.post(
    "/facilities", response_model=FacilityOut, status_code=201, tags=["facilities"]
)
def create_facility(body: FacilityIn, svc: Service, _: Admin):
    return FacilityOut.of(
        svc.create_facility(
            name=body.name, type_=body.type, city=body.city, address=body.address
        )
    )


# --------------------------------------------------------------------- doctors


@api.get(
    "/doctors",
    response_model=list[DoctorOut],
    tags=["doctors"],
    summary="Search doctors (name, specialty, city, price, rating)",
)
def search_doctors(
    svc: Service,
    user: MaybeUser,
    query: Annotated[str | None, Query(max_length=100)] = None,
    specialty: Specialty | None = None,
    city: Annotated[str | None, Query(max_length=100)] = None,
    max_price: Annotated[Decimal | None, Query(alias="maxPrice", ge=0)] = None,
    min_rating: Annotated[Decimal | None, Query(alias="minRating", ge=0, le=5)] = None,
    include_inactive: Annotated[bool, Query(alias="includeInactive")] = False,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    if include_inactive and not (user and user.is_staff):
        raise errors.Forbidden("only staff may list inactive doctors")
    found = svc.search(
        DoctorSearch(
            query,
            specialty,
            city,
            max_price,
            min_rating,
            include_inactive,
            limit,
            offset,
        )
    )
    return [DoctorOut.of(v) for v in found]


@api.get("/doctors/cities", response_model=list[str], tags=["doctors"])
def cities(svc: Service):
    return svc.cities()


@api.get("/doctors/{doctor_id}", response_model=DoctorOut, tags=["doctors"])
def get_doctor(doctor_id: uuid.UUID, svc: Service, user: MaybeUser):
    return DoctorOut.of(
        svc.get(doctor_id, include_inactive=bool(user and user.may_manage(doctor_id)))
    )


@api.post(
    "/doctors",
    response_model=DoctorOut,
    status_code=201,
    tags=["doctors"],
    summary="Create the profile of a doctor account (ADMIN)",
)
def create_doctor(body: DoctorIn, svc: Service, _: Admin):
    return DoctorOut.of(
        svc.create_doctor(
            doctor_id=body.id,
            first_name=body.first_name,
            last_name=body.last_name,
            specialty=body.specialty,
            facility_id=body.facility_id,
            price=body.price,
            languages=body.languages,
            bio=body.bio,
        )
    )


@api.patch("/doctors/{doctor_id}", response_model=DoctorOut, tags=["doctors"])
def update_doctor(doctor_id: uuid.UUID, body: DoctorPatch, svc: Service, user: User):
    changes = body.model_dump(exclude_unset=True, by_alias=False)
    if changes.keys() & DoctorPatch.ADMIN_ONLY and not user.is_admin:
        raise errors.Forbidden("only ADMIN or SUPER_ADMIN may change these fields")
    require_manage(user, doctor_id)
    return DoctorOut.of(svc.update_doctor(doctor_id, changes))


@api.put("/doctors/{doctor_id}/price", response_model=PriceOut, tags=["doctors"])
def set_price(doctor_id: uuid.UUID, body: PriceIn, svc: Service, user: User):
    require_manage(user, doctor_id)
    doctor = svc.set_price(doctor_id, body.price)
    return PriceOut(price=float(doctor.price), currency=doctor.currency)


# ---------------------------------------------------------------- availability


@api.get(
    "/doctors/{doctor_id}/slots",
    response_model=list[SlotOut],
    tags=["availability"],
    summary="Free and booked slots (clinic-local times, with offset)",
)
def slots(
    doctor_id: uuid.UUID,
    svc: Service,
    from_: Annotated[date | None, Query(alias="from")] = None,
    days: Annotated[int, Query(ge=1, le=60)] = 7,
):
    return [SlotOut.of(s) for s in svc.slots(doctor_id, from_, days)]


@api.get(
    "/doctors/{doctor_id}/working-hours",
    response_model=list[WorkingDayIO],
    tags=["availability"],
)
def get_working_hours(doctor_id: uuid.UUID, svc: Service, user: User):
    require_manage(user, doctor_id)
    return [WorkingDayIO.of(d) for d in svc.working_hours(doctor_id)]


@api.put(
    "/doctors/{doctor_id}/working-hours",
    response_model=list[WorkingDayIO],
    tags=["availability"],
    responses={
        409: {"description": "WORKING_HOURS_CONFLICT: booked appointments fall outside"}
    },
)
def set_working_hours(
    doctor_id: uuid.UUID, body: list[WorkingDayIO], svc: Service, user: User
):
    require_manage(user, doctor_id)
    try:
        days = [d.to_domain() for d in body]
    except ValueError as e:
        raise errors.InvalidInput(str(e)) from e
    return [WorkingDayIO.of(d) for d in svc.set_working_hours(doctor_id, days)]


@api.get(
    "/doctors/{doctor_id}/absences",
    response_model=list[AbsenceOut],
    tags=["availability"],
)
def list_absences(doctor_id: uuid.UUID, svc: Service, user: User):
    require_manage(user, doctor_id)
    return [AbsenceOut.of(a) for a in svc.absences(doctor_id)]


@api.post(
    "/doctors/{doctor_id}/absences",
    response_model=AbsenceOut,
    status_code=201,
    tags=["availability"],
    summary="Record an absence: publishes doctor.absence_recorded",
)
def add_absence(
    doctor_id: uuid.UUID,
    body: AbsenceIn,
    svc: Service,
    user: User,
    correlation_id: CorrelationId = None,
):
    require_manage(user, doctor_id)
    return AbsenceOut.of(
        svc.add_absence(
            doctor_id,
            from_date=body.from_,
            to_date=body.to,
            reason=body.reason,
            correlation_id=correlation_id,
        )
    )


@api.delete(
    "/doctors/{doctor_id}/absences/{absence_id}", status_code=204, tags=["availability"]
)
def delete_absence(
    doctor_id: uuid.UUID, absence_id: uuid.UUID, svc: Service, user: User
):
    require_manage(user, doctor_id)
    svc.delete_absence(doctor_id, absence_id)
    return Response(status_code=204)


# -------------------------------------------------------------------- internal


@internal.get(
    "/doctors/{doctor_id}/slot-check",
    response_model=SlotCheckOut,
    summary="Can this slot be booked? (for appointment-service)",
)
def slot_check(
    doctor_id: uuid.UUID,
    svc: Service,
    appointment_date: Annotated[date, Query(alias="date")],
    start: Annotated[
        str, Query(pattern=r"^([01]\d|2[0-3]):[0-5]\d$", examples=["09:30"])
    ],
):
    return SlotCheckOut.of(
        svc.check_slot(doctor_id, appointment_date, time.fromisoformat(start))
    )
