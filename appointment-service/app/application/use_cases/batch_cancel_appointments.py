from datetime import datetime, timezone
from uuid import uuid4

from app.application.dto.batch_cancel_appointments_request import (
    BatchCancelAppointmentsRequest,
)
from app.application.dto.batch_cancel_appointments_result import (
    BatchCancelAppointmentsResult,
    UnchangedAppointment,
)
from app.application.dto.outbox_event import OutboxEvent
from app.application.exceptions.appointment_exceptions import (
    AppointmentNotFoundError,
)
from app.application.interfaces.unit_of_work import UnitOfWork
from app.domain.enums.appointment_status import AppointmentStatus


class BatchCancelAppointmentsUseCase:
    """Cancel reserved appointments as one atomic operation."""

    def __init__(
        self,
        unit_of_work: UnitOfWork,
        correlation_id: str | None = None,
    ) -> None:
        self.unit_of_work = unit_of_work
        self.correlation_id = correlation_id or str(uuid4())

    def execute(
        self,
        request: BatchCancelAppointmentsRequest,
    ) -> BatchCancelAppointmentsResult:
        operations = (
            self.unit_of_work.availability_change_operation_repository
        )
        appointments = self.unit_of_work.appointment_repository

        try:
            if operations.operation_exists(request.operation_id):
                if not operations.matches_request(request):
                    raise ValueError(
                        "Operation ID has already been used for a different request"
                    )

                existing_result = operations.get_by_operation_id(
                    request.operation_id
                )

                if existing_result is None:
                    raise RuntimeError(
                        "Operation exists but has no completed result"
                    )

                self.unit_of_work.rollback()
                return existing_result

            try:
                operations.register_operation(request)
            except Exception:
                # A concurrent request may have registered this operation ID.
                self.unit_of_work.rollback()

                if (
                    operations.operation_exists(request.operation_id)
                    and operations.matches_request(request)
                ):
                    existing_result = operations.get_by_operation_id(
                        request.operation_id
                    )

                    if existing_result is not None:
                        self.unit_of_work.rollback()
                        return existing_result

                raise

            cancelled_ids = []
            unchanged_appointments = []

            for appointment_id in request.appointment_ids:
                appointment = appointments.get_by_id(appointment_id)

                if appointment is None:
                    raise AppointmentNotFoundError(
                        f"Appointment {appointment_id} was not found"
                    )

                if appointment.doctor_id != request.doctor_id:
                    raise ValueError(
                        f"Appointment {appointment_id} does not belong "
                        "to the requested doctor"
                    )

                if appointment.status == AppointmentStatus.RESERVED:
                    appointment.cancel_automatically(
                        request.cancellation_reason
                    )
                    appointments.save(appointment)

                    event = OutboxEvent(
                        event_id=uuid4(),
                        event_type="AppointmentCancelled",
                        event_version=1,
                        aggregate_id=appointment.id,
                        aggregate_version=appointment.version,
                        occurred_at=datetime.now(timezone.utc),
                        correlation_id=self.correlation_id,
                        producer="appointment-service",
                        payload={
                            "patient_id": str(appointment.patient_id),
                            "doctor_id": str(appointment.doctor_id),
                            "appointment_date": (
                                appointment.start_at.date().isoformat()
                            ),
                            "start_time": appointment.start_at.strftime("%H:%M"),
                            "end_time": appointment.end_at.strftime("%H:%M"),
                            "cancellation_reason": (
                                appointment.cancellation_reason
                            ),
                            "cancelled_by": None,
                        },
                    )

                    self.unit_of_work.outbox_repository.add(event)
                    cancelled_ids.append(appointment.id)
                else:
                    unchanged_appointments.append(
                        UnchangedAppointment(
                            appointment_id=appointment.id,
                            current_status=appointment.status,
                        )
                    )

            result = BatchCancelAppointmentsResult(
                operation_id=request.operation_id,
                cancelled_appointment_ids=tuple(cancelled_ids),
                unchanged_appointments=tuple(unchanged_appointments),
            )

            operations.save_result(result)
            self.unit_of_work.commit()

            return result

        except Exception:
            self.unit_of_work.rollback()
            raise