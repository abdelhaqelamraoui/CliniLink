
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from app.application.services.availability_service import AvailabilityService
from app.application.services.doctor_service import DoctorService
from app.presentation.api.doctor_routes import (
    MoneyResponse,
    get_availability_service,
    get_doctor_service,
    problem_response,
)

router = APIRouter(
    prefix="/internal/v1/doctors",
    tags=["Internal - Doctor Availability"],
)


class SlotCheckResponse(BaseModel):
    doctor_id: UUID
    available: bool
    consultation_price: MoneyResponse


@router.get(
    "/{doctor_id}/slots/check",
    response_model=SlotCheckResponse,
    summary="Check whether a doctor can accept a requested slot",
    description=(
        "Internal MS3 integration endpoint. Checks working schedules, "
        "absences and pending schedule changes. Does not reserve appointments."
    ),
    responses={
        400: {"description": "Invalid time interval (RFC 7807)."},
        404: {"description": "Doctor not found (RFC 7807)."},
        503: {"description": "Availability verification unavailable (RFC 7807)."},
    },
)
def check_doctor_slot(
    doctor_id: UUID,
    request: Request,
    correlation_id: str | None = Header(
        default=None,
        alias="X-Correlation-ID",
    ),
    start_at: datetime = Query(...),  # noqa: B008
    end_at: datetime = Query(...),  # noqa: B008
    doctor_service: DoctorService = Depends(get_doctor_service),  # noqa: B008
    availability_service: AvailabilityService = Depends(get_availability_service),  # noqa: B008
) -> SlotCheckResponse | JSONResponse:

    if not correlation_id or not correlation_id.strip():
        return problem_response(
            status=400,
            code="CORRELATION_ID_REQUIRED",
            title="Correlation ID required",
            detail="The X-Correlation-ID header must be provided.",
            instance=request.url.path,
        )

    try:
        UUID(correlation_id.strip())
    except ValueError:
        return problem_response(
            status=400,
            code="INVALID_CORRELATION_ID",
            title="Invalid correlation ID",
            detail="The X-Correlation-ID header must contain a valid UUID.",
            instance=request.url.path,
        )
    if (
        start_at.tzinfo is None
        or start_at.utcoffset() is None
        or end_at.tzinfo is None
        or end_at.utcoffset() is None
    ):
        return problem_response(
            status=400,
            code="TIMEZONE_REQUIRED",
            title="Timezone information required",
            detail="start_at and end_at must include timezone information.",
            instance=request.url.path,
        )

    if start_at >= end_at:
        return problem_response(
            status=400,
            code="INVALID_TIME_INTERVAL",
            title="Invalid time interval",
            detail="start_at must be earlier than end_at.",
            instance=request.url.path,
        )

    try:
        doctor = doctor_service.get_doctor(doctor_id)
    except LookupError:
        return problem_response(
            status=404,
            code="DOCTOR_NOT_FOUND",
            title="Doctor not found",
            detail=f"No doctor exists with ID {doctor_id}.",
            instance=request.url.path,
        )

    try:
        available = availability_service.is_available(
            doctor_id=doctor_id,
            start_at=start_at,
            end_at=end_at,
        )
    except SQLAlchemyError:
        return problem_response(
            status=503,
            code="AVAILABILITY_VERIFICATION_UNAVAILABLE",
            title="Availability verification unavailable",
            detail="The service could not verify the requested availability.",
            instance=request.url.path,
        )

    return SlotCheckResponse(
        doctor_id=doctor.id,
        available=available,
        consultation_price=MoneyResponse(
            amount=doctor.consultation_price.amount,
            currency=doctor.consultation_price.currency,
        ),
    )
