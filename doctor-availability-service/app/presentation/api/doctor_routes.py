from datetime import date, datetime, time
from decimal import Decimal
from math import ceil
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.application.services.availability_service import AvailabilityService
from app.application.services.doctor_service import DoctorService
from app.domain.entities.absence import Absence
from app.domain.entities.availability import Availability, DayOfWeek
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

from app.infrastructure.integrations.ms6_ratings_client import (
    MS6RatingsClient,
    RatingsNotFound,
    RatingsServiceUnavailable,
    get_ms6_ratings_client,
)

router = APIRouter(prefix="/api/v1/doctors", tags=["Doctors"])


class MoneyResponse(BaseModel):
    amount: Decimal
    currency: str

class PriceUpdateRequest(BaseModel):
    amount: Decimal = Field(
        ge=0,
        max_digits=10,
        decimal_places=2,
    )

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

class AbsenceCreateRequest(BaseModel):
    start_date: datetime
    end_date: datetime
    reason: str


class AbsenceResponse(BaseModel):
    id: UUID
    doctor_id: UUID
    start_date: datetime
    end_date: datetime
    reason: str

class AvailabilityRuleRequest(BaseModel):
    day: DayOfWeek
    start_time: time
    end_time: time
    slot_duration: int


class ScheduleChangeRequest(BaseModel):
    effective_from: datetime
    doctor_timezone: str
    rules: list[AvailabilityRuleRequest]


class ScheduleChangeResponse(BaseModel):
    operation_id: UUID
    doctor_id: UUID
    effective_from: datetime
    status: str

class PaginationResponse(BaseModel):
    page: int
    limit: int
    total_records: int
    total_pages: int


class DoctorSearchResponse(BaseModel):
    data: list[DoctorResponse]
    pagination: PaginationResponse


def get_doctor_service(db: Session = Depends(get_db)) -> DoctorService:  # noqa: B008
    return DoctorService(
        doctor_repository=SqlAlchemyDoctorRepository(db),
        absence_repository=SqlAlchemyAbsenceRepository(db),
    )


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


@router.post(
    "/{doctor_id}/absences",
    response_model=AbsenceResponse,
    status_code=201,
    summary="Register doctor absence",
    description=(
        "Register an absence for a doctor. The absence and its "
        "DoctorAbsenceRecorded event are persisted atomically."
    ),
    responses={
        400: {"description": "Invalid absence data (RFC 7807)."},
        404: {"description": "Doctor not found (RFC 7807)."},
    },
)
def record_doctor_absence(
    doctor_id: UUID,
    body: AbsenceCreateRequest,
    request: Request,
    correlation_id: str | None = Header(
        default=None,
        alias="X-Correlation-ID",
    ),
    doctor_service: DoctorService = Depends(get_doctor_service),  # noqa: B008
) -> AbsenceResponse | JSONResponse:

    if correlation_id and correlation_id.strip():
        try:
            correlation_id = UUID(correlation_id.strip())
        except ValueError:
            return problem_response(
                status=400,
                code="INVALID_CORRELATION_ID",
                title="Invalid correlation ID",
                detail="The X-Correlation-ID header must contain a valid UUID.",
                instance=request.url.path,
            )
    else:
        correlation_id = uuid4()

    if (
        body.start_date.tzinfo is None
        or body.start_date.utcoffset() is None
        or body.end_date.tzinfo is None
        or body.end_date.utcoffset() is None
    ):
        return problem_response(
            status=400,
            code="TIMEZONE_REQUIRED",
            title="Timezone required",
            detail="start_date and end_date must include timezone information.",
            instance=request.url.path,
        )

    if body.start_date >= body.end_date:
        return problem_response(
            status=400,
            code="INVALID_ABSENCE_INTERVAL",
            title="Invalid absence interval",
            detail="end_date must be later than start_date.",
            instance=request.url.path,
        )

    reason = body.reason.strip()

    if not reason:
        return problem_response(
            status=400,
            code="INVALID_ABSENCE_REASON",
            title="Invalid absence reason",
            detail="reason must not be empty.",
            instance=request.url.path,
        )

    absence = Absence(
        id=uuid4(),
        start_date=body.start_date,
        end_date=body.end_date,
        reason=reason,
    )

    try:
        doctor_service.record_absence(
            doctor_id=doctor_id,
            absence=absence,
            correlation_id=correlation_id,
        )
    except LookupError:
        return problem_response(
            status=404,
            code="DOCTOR_NOT_FOUND",
            title="Doctor not found",
            detail="No doctor profile exists for the supplied identifier.",
            instance=request.url.path,
        )

    return AbsenceResponse(
        id=absence.id,
        doctor_id=doctor_id,
        start_date=absence.start_date,
        end_date=absence.end_date,
        reason=absence.reason,
    )

@router.put(
    "/me/availability",
    response_model=ScheduleChangeResponse,
    summary="Request an availability schedule change",
    description=(
        "Submit a new recurring availability schedule. "
        "The change remains pending until appointment conflicts "
        "are resolved and the schedule is activated."
    ),
    responses={
        400: {"description": "Invalid schedule data (RFC 7807)."},
        401: {"description": "Missing or invalid user ID."},
        404: {"description": "Doctor profile not found (RFC 7807)."},
    },
)
def request_my_availability_change(
    body: ScheduleChangeRequest,
    request: Request,
    user_id: UUID = Header(alias="X-User-ID"),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
    availability_service: AvailabilityService = Depends(  # noqa: B008
        get_availability_service
    ),  # noqa: B008
) -> ScheduleChangeResponse | JSONResponse:

    doctor_repository = SqlAlchemyDoctorRepository(db)
    doctor = doctor_repository.get_by_user_id(user_id)

    if doctor is None:
        return problem_response(
            status=404,
            code="DOCTOR_NOT_FOUND",
            title="Doctor not found",
            detail="No doctor profile is associated with the supplied user ID.",
            instance=request.url.path,
        )

    rules = tuple(
        Availability(
            id=uuid4(),
            day=rule.day,
            start_time=rule.start_time,
            end_time=rule.end_time,
            slot_duration=rule.slot_duration,
        )
        for rule in body.rules
    )

    operation_id = uuid4()

    try:
        change = availability_service.request_schedule_change(
            doctor_id=doctor.id,
            effective_from=body.effective_from,
            doctor_timezone=body.doctor_timezone,
            rules=rules,
            operation_id=operation_id,
        )
    except (ValueError, LookupError) as exc:
        return problem_response(
            status=400,
            code="INVALID_SCHEDULE_CHANGE",
            title="Invalid schedule change",
            detail=str(exc),
            instance=request.url.path,
        )

    return ScheduleChangeResponse(
        operation_id=change.operation_id,
        doctor_id=change.doctor_id,
        effective_from=change.effective_from,
        status=change.status.value,
    )

@router.put(
    "/me/price",
    response_model=MoneyResponse,
    summary="Update my consultation price",
    description="Update the authenticated doctor's consultation price.",
    responses={
        401: {"description": "Missing or invalid user ID."},
        404: {"description": "Doctor profile not found (RFC 7807)."},
    },
)
def update_my_price(
    body: PriceUpdateRequest,
    request: Request,
    user_id: UUID = Header(alias="X-User-ID"),  # noqa: B008
    doctor_service: DoctorService = Depends(get_doctor_service),  # noqa: B008
) -> MoneyResponse | JSONResponse:
    doctor = doctor_service.get_doctor_by_user_id(user_id)

    if doctor is None:
        return problem_response(
            status=404,
            code="DOCTOR_NOT_FOUND",
            title="Doctor not found",
            detail="No doctor profile is associated with the supplied user ID.",
            instance=request.url.path,
        )

    price = Money(body.amount)

    doctor_service.set_price(doctor.id, price)

    return MoneyResponse(
        amount=price.amount,
        currency=price.currency,
    )

@router.get("/{doctor_id}/ratings")
async def get_doctor_ratings(
    doctor_id: UUID,
    ratings_client: MS6RatingsClient = Depends(
        get_ms6_ratings_client
    ),
):
    try:
        return await ratings_client.get_doctor_ratings(doctor_id)

    except RatingsNotFound:
        return JSONResponse(
            status_code=404,
            content={
                "type": "about:blank",
                "title": "Ratings Not Found",
                "status": 404,
                "code": "RATINGS_NOT_FOUND",
                "detail": "No ratings resource was found for this doctor.",
            },
        )

    except RatingsServiceUnavailable:
        return JSONResponse(
            status_code=503,
            content={
                "type": "about:blank",
                "title": "Ratings Service Unavailable",
                "status": 503,
                "code": "RATINGS_SERVICE_UNAVAILABLE",
                "detail": "Doctor ratings are temporarily unavailable.",
            },
        )
