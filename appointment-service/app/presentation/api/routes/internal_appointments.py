from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from app.application.dto.affected_period import AffectedPeriod
from app.application.dto.availability_change_request import (
    AvailabilityChangeRequest,
)
from app.application.dto.get_doctor_appointment_conflicts_request import (
    GetDoctorAppointmentConflictsRequest,
)
from app.application.dto.verify_appointment_completion_request import (
    VerifyAppointmentCompletionRequest,
)
from app.application.use_cases.get_doctor_appointment_conflicts import (
    GetDoctorAppointmentConflictsUseCase,
)
from app.application.use_cases.process_availability_change import (
    ProcessAvailabilityChangeUseCase,
)
from app.application.use_cases.verify_appointment_completion import (
    VerifyAppointmentCompletionUseCase,
)
from app.presentation.api.schemas.availability_change_request import (
    AvailabilityChangeAPIRequest,
    AvailabilityChangeAPIResponse,
)
from app.presentation.dependencies.internal_service_auth import (
    require_internal_service,
)
from app.presentation.dependencies.use_cases import (
    get_doctor_appointment_conflicts_use_case,
    get_process_availability_change_use_case,
    get_verify_appointment_completion_use_case,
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
    _: str = Depends(require_internal_service("ms2")),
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


@router.post(
    "/doctors/{doctor_id}/availability-changes",
    response_model=AvailabilityChangeAPIResponse,
    status_code=status.HTTP_200_OK,
)
def process_doctor_availability_change(
    doctor_id: UUID,
    request: AvailabilityChangeAPIRequest,
    _: str = Depends(require_internal_service("ms2")),
    use_case: ProcessAvailabilityChangeUseCase = Depends(
        get_process_availability_change_use_case
    ),
) -> AvailabilityChangeAPIResponse:
    """Cancel reserved appointments affected by an MS2 availability change."""

    application_request = AvailabilityChangeRequest(
        operation_id=request.operation_id,
        doctor_id=doctor_id,
        affected_periods=tuple(
            AffectedPeriod(
                start_at=period.start_at,
                end_at=period.end_at,
            )
            for period in request.affected_periods
        ),
    )

    try:
        result = use_case.execute(application_request)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    return AvailabilityChangeAPIResponse(
        operation_id=result.operation_id,
        success=result.success,
        cancelled_appointment_ids=list(
            result.cancelled_appointment_ids
        ),
    )


@router.get(
    "/{appointment_id}/verify-completion",
    response_model=dict[str, bool],
    status_code=status.HTTP_200_OK,
)
def verify_appointment_completion(
    appointment_id: UUID,
    doctor_id: UUID,
    _: str = Depends(require_internal_service("ms5")),
    use_case: VerifyAppointmentCompletionUseCase = Depends(
        get_verify_appointment_completion_use_case
    ),
) -> dict[str, bool]:
    """Verify completion and ownership by the specified doctor."""

    application_request = VerifyAppointmentCompletionRequest(
        appointment_id=appointment_id,
        doctor_id=doctor_id,
    )

    is_verified = use_case.execute(application_request)

    return {"is_verified": is_verified}