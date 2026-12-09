from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.application.use_cases.get_patient_appointments import (
    GetPatientAppointmentsUseCase,
)
from app.presentation.api.routes.appointments import CurrentViewer, out
from app.presentation.api.schemas.appointment_response import AppointmentResponse
from app.presentation.dependencies import use_cases as uc

router = APIRouter(prefix="/api/v1/patients", tags=["Patients"])


@router.get("/{patient_id}/appointments", response_model=list[AppointmentResponse])
def get_patient_appointments(
    patient_id: UUID,
    viewer: CurrentViewer,
    use_case: Annotated[
        GetPatientAppointmentsUseCase, Depends(uc.get_patient_appointments_use_case)
    ],
) -> list[AppointmentResponse]:
    """A patient's history, newest first: the patient themself, or staff."""
    return [out(a) for a in use_case.execute(patient_id, viewer)]
