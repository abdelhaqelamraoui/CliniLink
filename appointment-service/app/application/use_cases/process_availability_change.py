from datetime import datetime, timezone
from uuid import uuid4

from app.application.dto.availability_change_request import (
    AvailabilityChangeRequest,
)
from app.application.dto.availability_change_result import (
    AvailabilityChangeResult,
)
from app.application.dto.outbox_event import OutboxEvent
from app.application.interfaces.unit_of_work import UnitOfWork
from app.domain.enums.appointment_status import AppointmentStatus


class ProcessAvailabilityChangeUseCase:
    """Cancel reserved appointments affected by a doctor's availability change."""

    CANCELLATION_REASON = "Doctor availability changed"

    def __init__(
        self,
        unit_of_work: UnitOfWork,
        correlation_id: str | None = None,
    ) -> None:
        self.unit_of_work = unit_of_work
        self.correlation_id = correlation_id or str(uuid4())

    def execute(
        self,
        request: AvailabilityChangeRequest,
    ) -> AvailabilityChangeResult:
        operations = self.unit_of_work.availability_request_repository
        appointments = self.unit_of_work.appointment_repository

        try:
            if operations.operation_exists(request.operation_id):
                if not operations.matches(request):
                    raise ValueError(
                        "Operation ID has already been used for "
                        "a different availability request"
                    )

                existing_result = operations.get_result(request.operation_id)

                if existing_result is None:
                    raise RuntimeError(
                        "Availability request exists without a completed result"
                    )

                self.unit_of_work.rollback()
                return existing_result

            try:
                operations.register(request)
            except Exception:
                # A concurrent request may have registered the same operation.
                self.unit_of_work.rollback()

                if (
                    operations.operation_exists(request.operation_id)
                    and operations.matches(request)
                ):
                    existing_result = operations.get_result(
                        request.operation_id
                    )

                    if existing_result is not None:
                        self.unit_of_work.rollback()
                        return existing_result

                raise

            affected_appointments = {}

            for period in request.affected_periods:
                overlapping = appointments.find_reserved_overlapping_period(
                    request.doctor_id,
                    period.start_at,
                    period.end_at,
                )

                for appointment in overlapping:
                    affected_appointments[appointment.id] = appointment

            cancelled_ids = []

            for appointment in affected_appointments.values():
                # Recheck status before changing the aggregate.
                if appointment.status != AppointmentStatus.RESERVED:
                    continue

                appointment.cancel_automatically(
                    self.CANCELLATION_REASON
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
                        "cancellation_reason": self.CANCELLATION_REASON,
                        "cancelled_by": None,
                    },
                )

                self.unit_of_work.outbox_repository.add(event)
                cancelled_ids.append(appointment.id)

            result = AvailabilityChangeResult(
                operation_id=request.operation_id,
                success=True,
                cancelled_appointment_ids=tuple(cancelled_ids),
            )

            operations.save_result(result)
            self.unit_of_work.commit()

            return result

        except Exception:
            self.unit_of_work.rollback()
            raise