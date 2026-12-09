from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.application.dto.get_doctor_daily_appointments_request import (
    GetDoctorDailyAppointmentsRequest,
)
from app.application.exceptions.doctor_profile_service_unavailable_error import (
    DoctorProfileServiceUnavailableError,
)
from app.application.interfaces.doctor_profile_service import (
    DoctorProfileService,
)
from app.application.use_cases.get_doctor_daily_appointments import (
    GetDoctorDailyAppointmentsUseCase,
)
from app.presentation.api.schemas.appointment_response import (
    AppointmentResponse,
)
from app.presentation.dependencies.authentication import get_current_user
from app.presentation.dependencies.doctor_profile_service import (
    get_doctor_profile_service,
)
from app.presentation.dependencies.use_cases import (
    get_doctor_daily_appointments_use_case,
)
from app.presentation.security.authenticated_user import AuthenticatedUser
from app.presentation.security.authorization import (
    get_authenticated_doctor_id,
)


router = APIRouter(
    prefix="/api/v1/doctors",
    tags=["Doctors"],
)


@router.get(
    "/me/appointments",
    response_model=list[AppointmentResponse],
    status_code=status.HTTP_200_OK,
)
def get_doctor_daily_appointments(
    appointment_date: date = Query(..., alias="date"),
    user: AuthenticatedUser = Depends(get_current_user),
    use_case: GetDoctorDailyAppointmentsUseCase = Depends(
        get_doctor_daily_appointments_use_case
    ),
    doctor_profile_service: DoctorProfileService = Depends(
        get_doctor_profile_service
    ),
):
    """Return the authenticated doctor's appointments for a local date."""

    doctor_id = get_authenticated_doctor_id(user)

    try:
        timezone_name = doctor_profile_service.get_timezone(doctor_id)

    except DoctorProfileServiceUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Doctor profile service is currently unavailable.",
        ) from exc

    application_request = GetDoctorDailyAppointmentsRequest(
        doctor_id=doctor_id,
        appointment_date=appointment_date,
        timezone_name=timezone_name,
    )

    appointments = use_case.execute(application_request)

    return [
        AppointmentResponse.model_validate(appointment)
        for appointment in appointments
    ]