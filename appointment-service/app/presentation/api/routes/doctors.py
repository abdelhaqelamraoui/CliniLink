from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.application.use_cases.get_doctor_daily_appointments import (
    GetDoctorDailyAppointmentsUseCase,
)
from app.presentation.api.routes.appointments import CurrentViewer, out
from app.presentation.api.schemas.appointment_response import AppointmentResponse
from app.presentation.dependencies import use_cases as uc

router = APIRouter(prefix="/api/v1/doctors", tags=["Doctors"])


@router.get("/{doctor_id}/appointments", response_model=list[AppointmentResponse])
def get_doctor_daily_appointments(
    doctor_id: UUID,
    viewer: CurrentViewer,
    use_case: Annotated[
        GetDoctorDailyAppointmentsUseCase,
        Depends(uc.get_doctor_daily_appointments_use_case),
    ],
    day: Annotated[date, Query(alias="date", description="Clinic-local day")],
) -> list[AppointmentResponse]:
    """A doctor's agenda for one day: the doctor themself, or staff."""
    return [out(a) for a in use_case.execute(doctor_id, day, viewer)]
