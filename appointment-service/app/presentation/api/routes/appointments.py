from datetime import date, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, status

from app.application.dto.viewer import Viewer
from app.application.exceptions.appointment_exceptions import AppointmentNotFoundError
from app.application.use_cases.cancel_appointment import CancelAppointmentUseCase
from app.application.use_cases.complete_appointment import (
    CheckInAppointmentUseCase,
    CompleteAppointmentUseCase,
    MarkNoShowUseCase,
)
from app.application.use_cases.create_appointment import (
    CreateAppointmentRequest,
    CreateAppointmentUseCase,
)
from app.application.use_cases.get_appointment import (
    FindBookingUseCase,
    GetAppointmentUseCase,
)
from app.application.use_cases.get_daily_stats import GetDailyStatsUseCase
from app.application.use_cases.get_patient_appointments import (
    GetPatientAppointmentsUseCase,
)
from app.application.use_cases.reschedule_appointment import (
    RescheduleAppointmentUseCase,
)
from app.config import get_settings
from app.presentation.api.auth import current_viewer, require_patient
from app.presentation.api.schemas.appointment_request import (
    CancelAppointmentAPIRequest,
    CreateAppointmentAPIRequest,
    RescheduleAppointmentAPIRequest,
)
from app.presentation.api.schemas.appointment_response import (
    AppointmentResponse,
    DailyStatsResponse,
)
from app.presentation.dependencies import use_cases as uc

router = APIRouter(prefix="/api/v1/appointments", tags=["Appointments"])

CurrentViewer = Annotated[Viewer, Depends(current_viewer)]
CorrelationId = Annotated[str | None, Header(alias="X-Correlation-ID")]
IdempotencyKey = Annotated[
    str | None,
    Header(
        alias="Idempotency-Key",
        max_length=100,
        description="Reuse it when retrying, so a lost answer never books twice.",
    ),
]


def clinic_time(value: datetime) -> datetime:
    """A start without an offset is clinic-local time."""
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=get_settings().policy().clinic_tz)
    return value


def out(appointment) -> AppointmentResponse:
    return AppointmentResponse.of(appointment, get_settings().policy().clinic_tz)


@router.post(
    "",
    response_model=AppointmentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Book a slot (patients)",
    responses={
        409: {"description": "SLOT_TAKEN or SLOT_UNAVAILABLE (with reason)"},
        503: {"description": "AVAILABILITY_UNAVAILABLE: nothing was booked"},
    },
)
def create_appointment(
    request: CreateAppointmentAPIRequest,
    viewer: CurrentViewer,
    use_case: Annotated[
        CreateAppointmentUseCase, Depends(uc.get_create_appointment_use_case)
    ],
    idempotency_key: IdempotencyKey = None,
    correlation_id: CorrelationId = None,
) -> AppointmentResponse:
    require_patient(viewer)
    appointment = use_case.execute(
        CreateAppointmentRequest(
            patient_id=viewer.user_id,
            patient_name=viewer.name,
            doctor_id=request.doctor_id,
            start_at=clinic_time(request.start),
            reason=request.reason,
            idempotency_key=idempotency_key,
            correlation_id=correlation_id,
        )
    )
    return out(appointment)


@router.get("/me", response_model=list[AppointmentResponse], summary="My appointments")
def my_appointments(
    viewer: CurrentViewer,
    use_case: Annotated[
        GetPatientAppointmentsUseCase, Depends(uc.get_patient_appointments_use_case)
    ],
) -> list[AppointmentResponse]:
    return [out(a) for a in use_case.execute(viewer.user_id, viewer)]


@router.get(
    "/requests/{idempotency_key}",
    response_model=AppointmentResponse,
    summary="After a timeout: the booking made with this Idempotency-Key (404 if none)",
)
def find_booking(
    idempotency_key: str,
    viewer: CurrentViewer,
    use_case: Annotated[FindBookingUseCase, Depends(uc.get_find_booking_use_case)],
) -> AppointmentResponse:
    appointment = use_case.execute(idempotency_key, viewer)
    if appointment is None:
        raise AppointmentNotFoundError("No booking was made with this key.")
    return out(appointment)


@router.get(
    "/stats",
    response_model=DailyStatsResponse,
    summary="Appointment counts of one clinic-local day (STAFF, ADMIN, SUPER_ADMIN)",
)
def daily_stats(
    viewer: CurrentViewer,
    use_case: Annotated[GetDailyStatsUseCase, Depends(uc.get_daily_stats_use_case)],
    day: Annotated[date | None, Query(alias="date", description="Defaults to today")] = None,
) -> DailyStatsResponse:
    policy = get_settings().policy()
    stats = use_case.execute(day or datetime.now(policy.clinic_tz).date(), viewer)
    return DailyStatsResponse(
        day=stats.day, booked=stats.booked, cancelled=stats.cancelled, by_status=stats.by_status
    )


@router.get("/{appointment_id}", response_model=AppointmentResponse)
def get_appointment(
    appointment_id: UUID,
    viewer: CurrentViewer,
    use_case: Annotated[GetAppointmentUseCase, Depends(uc.get_appointment_use_case)],
) -> AppointmentResponse:
    return out(use_case.execute(appointment_id, viewer))


@router.post(
    "/{appointment_id}/cancel",
    response_model=AppointmentResponse,
    responses={409: {"description": "INVALID_STATUS or NOTICE_TOO_SHORT"}},
)
def cancel_appointment(
    appointment_id: UUID,
    viewer: CurrentViewer,
    use_case: Annotated[
        CancelAppointmentUseCase, Depends(uc.get_cancel_appointment_use_case)
    ],
    request: CancelAppointmentAPIRequest | None = None,
    correlation_id: CorrelationId = None,
) -> AppointmentResponse:
    reason = request.reason if request else None
    return out(use_case.execute(appointment_id, viewer, reason, correlation_id))


@router.post(
    "/{appointment_id}/reschedule",
    response_model=AppointmentResponse,
    responses={409: {"description": "SLOT_TAKEN, SLOT_UNAVAILABLE, NOTICE_TOO_SHORT"}},
)
def reschedule_appointment(
    appointment_id: UUID,
    request: RescheduleAppointmentAPIRequest,
    viewer: CurrentViewer,
    use_case: Annotated[
        RescheduleAppointmentUseCase, Depends(uc.get_reschedule_appointment_use_case)
    ],
    correlation_id: CorrelationId = None,
) -> AppointmentResponse:
    return out(
        use_case.execute(
            appointment_id, clinic_time(request.start), viewer, correlation_id
        )
    )


@router.post(
    "/{appointment_id}/check-in",
    response_model=AppointmentResponse,
    summary="The patient has arrived (the doctor or staff)",
)
def check_in(
    appointment_id: UUID,
    viewer: CurrentViewer,
    use_case: Annotated[CheckInAppointmentUseCase, Depends(uc.get_check_in_use_case)],
    correlation_id: CorrelationId = None,
) -> AppointmentResponse:
    return out(use_case.execute(appointment_id, viewer, correlation_id))


@router.post(
    "/{appointment_id}/no-show",
    response_model=AppointmentResponse,
    summary="The patient did not come (the doctor or staff)",
)
def no_show(
    appointment_id: UUID,
    viewer: CurrentViewer,
    use_case: Annotated[MarkNoShowUseCase, Depends(uc.get_no_show_use_case)],
    correlation_id: CorrelationId = None,
) -> AppointmentResponse:
    return out(use_case.execute(appointment_id, viewer, correlation_id))


@router.post(
    "/{appointment_id}/complete",
    response_model=AppointmentResponse,
    summary="The consultation took place (the doctor or staff)",
)
def complete(
    appointment_id: UUID,
    viewer: CurrentViewer,
    use_case: Annotated[
        CompleteAppointmentUseCase, Depends(uc.get_complete_appointment_use_case)
    ],
    correlation_id: CorrelationId = None,
) -> AppointmentResponse:
    return out(use_case.execute(appointment_id, viewer, correlation_id))
