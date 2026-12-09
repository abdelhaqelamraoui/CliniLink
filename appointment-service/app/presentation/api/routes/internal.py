from uuid import UUID

from fastapi import APIRouter, Depends

from app.application.exceptions.appointment_exceptions import AppointmentNotFoundError
from app.config import get_settings
from app.presentation.api.auth import internal_caller
from app.presentation.api.schemas.appointment_response import (
    InternalAppointmentResponse,
)
from app.presentation.dependencies.use_cases import UoW

router = APIRouter(
    prefix="/internal/v1",
    tags=["Internal (service to service)"],
    dependencies=[Depends(internal_caller)],
)


@router.get(
    "/appointments/{appointment_id}", response_model=InternalAppointmentResponse
)
def get_appointment_for_service(
    appointment_id: UUID, uow: UoW
) -> InternalAppointmentResponse:
    """For feedback-service (may this patient rate it?) and medical-records-service (may
    this doctor write the report?): owners and status."""
    appointment = uow.appointment_repository.get_by_id(appointment_id)
    if appointment is None:
        raise AppointmentNotFoundError("Appointment not found.")
    return InternalAppointmentResponse.of(
        appointment, get_settings().policy().clinic_tz
    )
