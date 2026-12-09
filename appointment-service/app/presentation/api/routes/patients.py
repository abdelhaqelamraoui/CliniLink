from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.application.dto.get_patient_appointments_request import (
    GetPatientAppointmentsRequest,
)
from app.application.use_cases.get_patient_appointments import (
    GetPatientAppointmentsUseCase,
)
from app.presentation.api.schemas.appointment_response import (
    AppointmentResponse,
)
from app.presentation.dependencies.use_cases import (
    get_patient_appointments_use_case,
)


router = APIRouter(
    prefix="/api/v1/patients",
    tags=["Patients"],
)


@router.get(
    "/{patient_id}/appointments",
    response_model=list[AppointmentResponse],
    status_code=status.HTTP_200_OK,
)
def get_patient_appointments(
    patient_id: UUID,
    use_case: GetPatientAppointmentsUseCase = Depends(
        get_patient_appointments_use_case
    ),
) -> list[AppointmentResponse]:
    """Retrieve all appointments belonging to a patient."""

    application_request = GetPatientAppointmentsRequest(
        patient_id=patient_id
    )
    appointments = use_case.execute(application_request)

    return [
        AppointmentResponse.model_validate(appointment)
        for appointment in appointments
    ]