
from fastapi import APIRouter, Depends, status

from app.application.use_cases.create_appointment import (
    CreateAppointmentUseCase,
)
from app.presentation.api.mappers.appointment_mapper import (
    to_create_appointment_request,
)
from app.presentation.api.schemas.appointment_request import (
    CreateAppointmentAPIRequest,
)
from app.presentation.api.schemas.appointment_response import (
    AppointmentResponse,
)
from app.presentation.dependencies.use_cases import (
    get_create_appointment_use_case,
)


router = APIRouter(
    prefix="/api/v1/appointments",
    tags=["Appointments"],
)


@router.post(
    "",
    response_model=AppointmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_appointment(
    request: CreateAppointmentAPIRequest,
    use_case: CreateAppointmentUseCase = Depends(
        get_create_appointment_use_case
    ),
) -> AppointmentResponse:
    """Create an appointment after checking doctor availability."""

    application_request = to_create_appointment_request(request)
    appointment = use_case.execute(application_request)

    return AppointmentResponse.model_validate(appointment)
