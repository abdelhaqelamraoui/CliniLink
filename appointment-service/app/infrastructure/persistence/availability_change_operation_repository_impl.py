from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.dto.batch_cancel_appointments_request import (
    BatchCancelAppointmentsRequest,
)
from app.application.dto.batch_cancel_appointments_result import (
    BatchCancelAppointmentsResult,
    UnchangedAppointment,
)
from app.application.interfaces.availability_change_operation_repository import (
    AvailabilityChangeOperationRepository,
)
from app.domain.enums.appointment_status import AppointmentStatus
from app.infrastructure.persistence.availability_change_operation_model import (
    AvailabilityChangeOperationModel,
)

class SqlAlchemyAvailabilityChangeOperationRepository(
    AvailabilityChangeOperationRepository
):
    """SQLAlchemy implementation of operation persistence."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def operation_exists(self, operation_id: UUID) -> bool:
        return (
            self.session.get(
                AvailabilityChangeOperationModel,
                operation_id,
            )
            is not None
        )

    def get_by_operation_id(
        self,
        operation_id: UUID,
    ) -> BatchCancelAppointmentsResult | None:
        statement = select(AvailabilityChangeOperationModel).where(
            AvailabilityChangeOperationModel.operation_id == operation_id
        )
        model = self.session.scalar(statement)

        if model is None:
            return None

        if (
            model.cancelled_appointment_ids is None
            or model.unchanged_appointments is None
        ):
            return None

        return BatchCancelAppointmentsResult(
            operation_id=model.operation_id,
            cancelled_appointment_ids=tuple(
                UUID(value)
                for value in model.cancelled_appointment_ids
            ),
            unchanged_appointments=tuple(
                UnchangedAppointment(
                    appointment_id=UUID(item["appointment_id"]),
                    current_status=AppointmentStatus(item["current_status"]),
                )
                for item in model.unchanged_appointments
            ),
        )

    def register_operation(
        self,
        request: BatchCancelAppointmentsRequest,
    ) -> None:
        model = AvailabilityChangeOperationModel(
            operation_id=request.operation_id,
            doctor_id=request.doctor_id,
            appointment_ids=[
                str(appointment_id)
                for appointment_id in request.appointment_ids
            ],
            cancellation_reason=request.cancellation_reason,
        )

        self.session.add(model)
        self.session.flush()

    def matches_request(
        self,
        request: BatchCancelAppointmentsRequest,
    ) -> bool:
        model = self.session.get(
            AvailabilityChangeOperationModel,
            request.operation_id,
        )

        if model is None:
            return False

        return (
            model.doctor_id == request.doctor_id
            and model.appointment_ids
            == [
                str(appointment_id)
                for appointment_id in request.appointment_ids
            ]
            and model.cancellation_reason == request.cancellation_reason
        )

    def save_result(
        self,
        result: BatchCancelAppointmentsResult,
    ) -> None:
        model = self.session.get(
            AvailabilityChangeOperationModel,
            result.operation_id,
        )

        if model is None:
            raise ValueError(
                "Cannot save a result for an operation that has not been registered"
            )

        model.cancelled_appointment_ids = [
            str(appointment_id)
            for appointment_id in result.cancelled_appointment_ids
        ]

        model.unchanged_appointments = [
            {
                "appointment_id": str(item.appointment_id),
                "current_status": item.current_status.value,
            }
            for item in result.unchanged_appointments
        ]

        self.session.flush()