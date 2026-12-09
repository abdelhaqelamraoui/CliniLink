
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from app.application.dto.get_doctor_appointment_conflicts_request import (
    GetDoctorAppointmentConflictsRequest,
)
from app.application.use_cases.get_doctor_appointment_conflicts import (
    GetDoctorAppointmentConflictsUseCase,
)
from app.presentation.dependencies.use_cases import (
    get_doctor_appointment_conflicts_use_case,
)


router = APIRouter(
    prefix="/internal/v1/appointments",
    tags=["Internal Appointments"],
)


@router.get(
    "/doctors/{doctor_id}/conflicts",
    response_model=dict[str, bool],
    status_code=status.HTTP_200_OK,
)
def get_doctor_appointment_conflicts(
    doctor_id: UUID,
    start_at: datetime,
    end_at: datetime,
    use_case: GetDoctorAppointmentConflictsUseCase = Depends(
        get_doctor_appointment_conflicts_use_case
    ),
) -> dict[str, bool]:
    """Check whether reserved appointments overlap a proposed period."""

    if (
        start_at.tzinfo is None
        or start_at.utcoffset() is None
        or end_at.tzinfo is None
        or end_at.utcoffset() is None
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Period datetimes must include timezone information.",
        )

    if start_at >= end_at:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Period start must be earlier than period end.",
        )

    application_request = GetDoctorAppointmentConflictsRequest(
        doctor_id=doctor_id,
        start_at=start_at,
        end_at=end_at,
    )

    has_conflicts = use_case.execute(application_request)

    return {"has_conflicts": has_conflicts}
