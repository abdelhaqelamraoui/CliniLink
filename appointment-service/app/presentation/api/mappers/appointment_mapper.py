from uuid import UUID

from app.application.dto.cancel_appointment_request import (
    CancelAppointmentRequest,
)
from app.application.dto.create_appointment_request import (
    CreateAppointmentRequest,
)
from app.application.dto.reschedule_appointment_request import (
    RescheduleAppointmentRequest,
)
from app.presentation.api.schemas.appointment_request import (
    CancelAppointmentAPIRequest,
    CreateAppointmentAPIRequest,
    RescheduleAppointmentAPIRequest,
)


def to_create_appointment_request(
    request: CreateAppointmentAPIRequest,
    patient_id: UUID,
) -> CreateAppointmentRequest:
    """Map the HTTP request and authenticated patient to an application DTO."""

    return CreateAppointmentRequest(
        patient_id=patient_id,
        doctor_id=request.doctor_id,
        facility_id=request.facility_id,
        start_at=request.start_at,
        end_at=request.end_at,
    )


def to_cancel_appointment_request(
    appointment_id: UUID,
    request: CancelAppointmentAPIRequest,
    cancelled_by: UUID,
) -> CancelAppointmentRequest:
    """Map the HTTP request and authenticated actor to an application DTO."""

    return CancelAppointmentRequest(
        appointment_id=appointment_id,
        cancellation_reason=request.cancellation_reason,
        cancelled_by=cancelled_by,
    )


def to_reschedule_appointment_request(
    appointment_id: UUID,
    request: RescheduleAppointmentAPIRequest,
) -> RescheduleAppointmentRequest:
    """Convert an HTTP rescheduling request into an application DTO."""

    return RescheduleAppointmentRequest(
        appointment_id=appointment_id,
        new_start_at=request.new_start_at,
        new_end_at=request.new_end_at,
    )