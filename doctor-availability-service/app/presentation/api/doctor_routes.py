from datetime import date, datetime
from decimal import Decimal
from math import ceil
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.application.services.availability_service import AvailabilityService
from app.application.services.doctor_service import DoctorService
from app.domain.value_objects.doctor_search_criteria import DoctorSearchCriteria
from app.domain.value_objects.money import Money
from app.infrastructure.persistence.absence_repository import (
    SqlAlchemyAbsenceRepository,
)
from app.infrastructure.persistence.availability_repository import (
    SqlAlchemyAvailabilityRepository,
)
from app.infrastructure.persistence.database import get_db
from app.infrastructure.persistence.doctor_repository import (
    SqlAlchemyDoctorRepository,
)
from app.infrastructure.persistence.pending_schedule_change_repository import (
    SqlAlchemyPendingScheduleChangeRepository,
)

router = APIRouter(prefix="/api/v1/doctors", tags=["Doctors"])


class MoneyResponse(BaseModel):
    amount: Decimal
    currency: str


class DoctorResponse(BaseModel):
    id: UUID
    facility_id: UUID
    name: str
    specialty: str
    consultation_price: MoneyResponse
    average_rating: float
    rating_count: int


class AvailableSlotResponse(BaseModel):
    start_at: datetime
    end_at: datetime


class DoctorAvailabilityResponse(BaseModel):
    doctor_id: UUID
    slots: list[AvailableSlotResponse]


class PaginationResponse(BaseModel):
    page: int
    limit: int
    total_records: int
    total_pages: int


class DoctorSearchResponse(BaseModel):
    data: list[DoctorResponse]
    pagination: PaginationResponse


def get_doctor_service(db: Session = Depends(get_db)) -> DoctorService:  # noqa: B008
    repository = SqlAlchemyDoctorRepository(db)
    return DoctorService(doctor_repository=repository)



def get_availability_service(
    db: Session = Depends(get_db),  # noqa: B008
) -> AvailabilityService:
    return AvailabilityService(
        availability_repository=SqlAlchemyAvailabilityRepository(db),
        absence_repository=SqlAlchemyAbsenceRepository(db),
        pending_schedule_change_repository=(
            SqlAlchemyPendingScheduleChangeRepository(db)
        ),
    )


def problem_response(
    *,
    status: int,
    code: str,
    title: str,
    detail: str,
    instance: str,
) -> JSONResponse:
    content = {
        "type": f"https://clinilink.com/errors/{code.lower().replace('_', '-')}",
        "title": title,
        "status": status,
        "code": code,
        "detail": detail,
        "instance": instance,
    }

    return JSONResponse(
        status_code=status,
        content=content,
        media_type="application/problem+json",
    )


@router.get(
    "",
    response_model=DoctorSearchResponse,
    summary="Search doctors",
    description=(
        "Search publicly available doctor profiles using name, specialty, "
        "consultation price and rating filters. Results are paginated."
    ),
    responses={
        400: {"description": "Invalid search parameters (RFC 7807)."},
        501: {"description": "Location-based search is not implemented (RFC 7807)."},
    },
)
def search_doctors(
    request: Request,
    name: str | None = Query(default=None),
    specialty: str | None = Query(default=None),
    min_price: Decimal | None = Query(default=None, ge=0),  # noqa: B008
    max_price: Decimal | None = Query(default=None, ge=0),  # noqa: B008
    min_rating: float | None = Query(default=None),
    location: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    doctor_service: DoctorService = Depends(get_doctor_service),  # noqa: B008
) -> DoctorSearchResponse | JSONResponse:

    if min_price is not None and max_price is not None:
        if min_price > max_price:
            return problem_response(
                status=400,
                code="INVALID_PRICE_RANGE",
                title="Invalid price range",
                detail="min_price must be less than or equal to max_price.",
                instance=request.url.path,
            )

    if location is not None and location.strip():
        return problem_response(
            status=501,
            code="LOCATION_SEARCH_NOT_IMPLEMENTED",
            title="Location search not implemented",
            detail=(
                "Location-based doctor search requires facility location data, "
                "which is not currently available in this service."
            ),
            instance=request.url.path,
        )

    criteria = DoctorSearchCriteria(
        name=name or "",
        specialty=specialty or "",
        min_price=Money(min_price) if min_price is not None else None,
        max_price=Money(max_price) if max_price is not None else None,
        min_rating=min_rating,
        location=location,
    )

    doctors, total_records = doctor_service.search_paginated(
        criteria=criteria,
        page=page,
        limit=limit,
    )

    return DoctorSearchResponse(
        data=[
            DoctorResponse(
                id=doctor.id,
                facility_id=doctor.facility_id,
                name=doctor.name,
                specialty=doctor.specialty,
                consultation_price=MoneyResponse(
                    amount=doctor.consultation_price.amount,
                    currency=doctor.consultation_price.currency,
                ),
                average_rating=doctor.average_rating,
                rating_count=doctor.rating_count,
            )
            for doctor in doctors
        ],
        pagination=PaginationResponse(
            page=page,
            limit=limit,
            total_records=total_records,
            total_pages=ceil(total_records / limit),
        ),
    )


@router.get(
    "/{doctor_id}",
    response_model=DoctorResponse,
    summary="Retrieve doctor details",
    description="Retrieve the publicly available profile details of a doctor.",
    responses={
        404: {"description": "Doctor not found (RFC 7807)."},
    },
)
def get_doctor(
    doctor_id: UUID,
    request: Request,
    doctor_service: DoctorService = Depends(get_doctor_service),  # noqa: B008
) -> DoctorResponse | JSONResponse:
    try:
        doctor = doctor_service.get_doctor(doctor_id)
    except LookupError:
        return problem_response(
            status=404,
            code="DOCTOR_NOT_FOUND",
            title="Doctor not found",
            detail="No doctor profile exists for the supplied identifier.",
            instance=request.url.path,
        )

    return DoctorResponse(
        id=doctor.id,
        facility_id=doctor.facility_id,
        name=doctor.name,
        specialty=doctor.specialty,
        consultation_price=MoneyResponse(
            amount=doctor.consultation_price.amount,
            currency=doctor.consultation_price.currency,
        ),
        average_rating=doctor.average_rating,
        rating_count=doctor.rating_count,
    )


@router.get(
    "/{doctor_id}/availability",
    response_model=DoctorAvailabilityResponse,
    summary="Retrieve doctor availability",
    description=(
        "Retrieve potential appointment intervals based on the doctor's "
        "working schedule and registered absences. Appointment bookings "
        "are managed separately by the appointment service."
    ),
    responses={
        400: {"description": "Invalid date range (RFC 7807)."},
        404: {"description": "Doctor not found (RFC 7807)."},
    },
)
def get_doctor_availability(
    doctor_id: UUID,
    request: Request,
    start_date: date = Query(...),  # noqa: B008
    end_date: date = Query(...),  # noqa: B008
    doctor_service: DoctorService = Depends(get_doctor_service),  # noqa: B008
    availability_service: AvailabilityService = Depends(get_availability_service),  # noqa: B008
) -> DoctorAvailabilityResponse | JSONResponse:
    if start_date > end_date:
        return problem_response(
            status=400,
            code="INVALID_DATE_RANGE",
            title="Invalid date range",
            detail="start_date must be on or before end_date.",
            instance=request.url.path,
        )

    try:
        doctor_service.get_doctor(doctor_id)
    except LookupError:
        return problem_response(
            status=404,
            code="DOCTOR_NOT_FOUND",
            title="Doctor not found",
            detail="No doctor profile exists for the supplied identifier.",
            instance=request.url.path,
        )

    slots = availability_service.get_available_slots(
        doctor_id,
        start_date,
        end_date,
    )

    return DoctorAvailabilityResponse(
        doctor_id=doctor_id,
        slots=[
            AvailableSlotResponse(start_at=start, end_at=end)
            for start, end in slots
        ],
    )
