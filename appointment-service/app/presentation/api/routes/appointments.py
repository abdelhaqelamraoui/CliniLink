from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.responses import Response

from app.application.dto.check_in_appointment_request import (
    CheckInAppointmentRequest,
)
from app.application.dto.complete_appointment_request import (
    CompleteAppointmentRequest,
)
from app.application.dto.get_appointment_request import (
    GetAppointmentRequest,
)
from app.application.use_cases.cancel_appointment import (
    CancelAppointmentUseCase,
)
from app.application.use_cases.check_in_appointment import (
    CheckInAppointmentUseCase,
)
from app.application.use_cases.complete_appointment import (
    CompleteAppointmentUseCase,
)
from app.application.use_cases.create_appointment import (
    CreateAppointmentUseCase,
)
from app.application.use_cases.get_appointment import (
    GetAppointmentUseCase,
)
from app.application.use_cases.reschedule_appointment import (
    RescheduleAppointmentUseCase,
)
from app.presentation.api.idempotency import (
    replay_or_register,
    save_idempotent_response,
)
from app.presentation.api.mappers.appointment_mapper import (
    to_cancel_appointment_request,
    to_create_appointment_request,
    to_reschedule_appointment_request,
)
from app.presentation.api.schemas.appointment_request import (
    CancelAppointmentAPIRequest,
    CreateAppointmentAPIRequest,
    RescheduleAppointmentAPIRequest,
)
from app.presentation.api.schemas.appointment_response import (
    AppointmentResponse,
)
from app.presentation.dependencies.authentication import get_current_user
from app.presentation.dependencies.use_cases import (
    get_appointment_use_case,
    get_cancel_appointment_use_case,
    get_check_in_appointment_use_case,
    get_complete_appointment_use_case,
    get_create_appointment_use_case,
    get_reschedule_appointment_use_case,
)
from app.presentation.security.authenticated_user import AuthenticatedUser
from app.presentation.security.authorization import (
    get_authenticated_doctor_id,
    get_authenticated_patient_id,
    require_appointment_read_access,
    require_doctor_ownership,
    require_patient_ownership,
)


router = APIRouter(
    prefix="/api/v1/appointments",
    tags=["Appointments"],
)


def _execute_idempotent_write(
    use_case,
    operation: str,
    idempotency_key: UUID,
    payload: dict,
    application_request,
    response_status: int,
) -> Response | AppointmentResponse:
    """Execute a write operation and persist its response atomically."""

    unit_of_work = use_case.unit_of_work

    try:
        replay = replay_or_register(
            unit_of_work,
            operation,
            idempotency_key,
            payload,
        )

        if replay is not None:
            return replay

        appointment = use_case.execute(
            application_request,
            commit=False,
        )

        response = AppointmentResponse.model_validate(appointment)

        save_idempotent_response(
            unit_of_work,
            operation,
            idempotency_key,
            response.model_dump(mode="json"),
            response_status,
        )

        unit_of_work.commit()

        return response

    except Exception:
        unit_of_work.rollback()
        raise


def _authorize_existing_patient_appointment(
    use_case,
    appointment_id: UUID,
    patient_id: UUID,
) -> None:
    """Check patient ownership before executing a patient write."""

    appointment = use_case.unit_of_work.appointment_repository.get_by_id(
        appointment_id
    )

    if appointment is not None:
        require_patient_ownership(appointment, patient_id)


def _authorize_existing_doctor_appointment(
    use_case,
    appointment_id: UUID,
    doctor_id: UUID,
) -> None:
    """Check doctor ownership before executing a doctor write."""

    appointment = use_case.unit_of_work.appointment_repository.get_by_id(
        appointment_id
    )

    if appointment is not None:
        require_doctor_ownership(appointment, doctor_id)


@router.post(
    "",
    response_model=AppointmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_appointment(
    request: CreateAppointmentAPIRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    idempotency_key: UUID = Header(alias="Idempotency-Key"),
    use_case: CreateAppointmentUseCase = Depends(
        get_create_appointment_use_case
    ),
) -> Response | AppointmentResponse:
    """Create an appointment for the authenticated patient."""

    patient_id = get_authenticated_patient_id(user)
    application_request = to_create_appointment_request(
        request,
        patient_id,
    )

    return _execute_idempotent_write(
        use_case=use_case,
        operation="appointments.create",
        idempotency_key=idempotency_key,
        payload={
            **request.model_dump(mode="json"),
            "authenticated_patient_id": str(patient_id),
        },
        application_request=application_request,
        response_status=status.HTTP_201_CREATED,
    )


@router.get(
    "/{appointment_id}",
    response_model=AppointmentResponse,
    status_code=status.HTTP_200_OK,
)
def get_appointment(
    appointment_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    use_case: GetAppointmentUseCase = Depends(
        get_appointment_use_case
    ),
) -> AppointmentResponse:
    """Retrieve an appointment belonging to the authenticated patient or doctor."""

    application_request = GetAppointmentRequest(
        appointment_id=appointment_id
    )
    appointment = use_case.execute(application_request)

    require_appointment_read_access(appointment, user)

    return AppointmentResponse.model_validate(appointment)


@router.post(
    "/{appointment_id}/cancel",
    response_model=AppointmentResponse,
    status_code=status.HTTP_200_OK,
)
def cancel_appointment(
    appointment_id: UUID,
    request: CancelAppointmentAPIRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    idempotency_key: UUID = Header(alias="Idempotency-Key"),
    use_case: CancelAppointmentUseCase = Depends(
        get_cancel_appointment_use_case
    ),
) -> Response | AppointmentResponse:
    """Cancel an appointment belonging to the authenticated patient."""

    patient_id = get_authenticated_patient_id(user)

    _authorize_existing_patient_appointment(
        use_case,
        appointment_id,
        patient_id,
    )

    application_request = to_cancel_appointment_request(
        appointment_id,
        request,
        cancelled_by=patient_id,
    )

    return _execute_idempotent_write(
        use_case=use_case,
        operation="appointments.cancel",
        idempotency_key=idempotency_key,
        payload={
            "appointment_id": str(appointment_id),
            **request.model_dump(mode="json"),
            "authenticated_patient_id": str(patient_id),
        },
        application_request=application_request,
        response_status=status.HTTP_200_OK,
    )


@router.post(
    "/{appointment_id}/reschedule",
    response_model=AppointmentResponse,
    status_code=status.HTTP_200_OK,
)
def reschedule_appointment(
    appointment_id: UUID,
    request: RescheduleAppointmentAPIRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    idempotency_key: UUID = Header(alias="Idempotency-Key"),
    use_case: RescheduleAppointmentUseCase = Depends(
        get_reschedule_appointment_use_case
    ),
) -> Response | AppointmentResponse:
    """Reschedule an appointment belonging to the authenticated patient."""

    patient_id = get_authenticated_patient_id(user)

    _authorize_existing_patient_appointment(
        use_case,
        appointment_id,
        patient_id,
    )

    application_request = to_reschedule_appointment_request(
        appointment_id,
        request,
    )

    return _execute_idempotent_write(
        use_case=use_case,
        operation="appointments.reschedule",
        idempotency_key=idempotency_key,
        payload={
            "appointment_id": str(appointment_id),
            **request.model_dump(mode="json"),
            "authenticated_patient_id": str(patient_id),
        },
        application_request=application_request,
        response_status=status.HTTP_200_OK,
    )


@router.post(
    "/{appointment_id}/complete",
    response_model=AppointmentResponse,
    status_code=status.HTTP_200_OK,
)
def complete_appointment(
    appointment_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    idempotency_key: UUID = Header(alias="Idempotency-Key"),
    use_case: CompleteAppointmentUseCase = Depends(
        get_complete_appointment_use_case
    ),
) -> Response | AppointmentResponse:
    """Complete an appointment assigned to the authenticated doctor."""

    doctor_id = get_authenticated_doctor_id(user)

    _authorize_existing_doctor_appointment(
        use_case,
        appointment_id,
        doctor_id,
    )

    application_request = CompleteAppointmentRequest(
        appointment_id=appointment_id
    )

    return _execute_idempotent_write(
        use_case=use_case,
        operation="appointments.complete",
        idempotency_key=idempotency_key,
        payload={
            "appointment_id": str(appointment_id),
            "authenticated_doctor_id": str(doctor_id),
        },
        application_request=application_request,
        response_status=status.HTTP_200_OK,
    )


@router.post(
    "/{appointment_id}/check-in",
    response_model=AppointmentResponse,
    status_code=status.HTTP_200_OK,
)
def check_in_appointment(
    appointment_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    idempotency_key: UUID = Header(alias="Idempotency-Key"),
    use_case: CheckInAppointmentUseCase = Depends(
        get_check_in_appointment_use_case
    ),
) -> Response | AppointmentResponse:
    """Record check-in for an appointment assigned to the authenticated doctor."""

    doctor_id = get_authenticated_doctor_id(user)

    _authorize_existing_doctor_appointment(
        use_case,
        appointment_id,
        doctor_id,
    )

    application_request = CheckInAppointmentRequest(
        appointment_id=appointment_id,
        checked_in_at=datetime.now(timezone.utc),
    )

    return _execute_idempotent_write(
        use_case=use_case,
        operation="appointments.check_in",
        idempotency_key=idempotency_key,
        payload={
            "appointment_id": str(appointment_id),
            "authenticated_doctor_id": str(doctor_id),
        },
        application_request=application_request,
        response_status=status.HTTP_200_OK,
    )