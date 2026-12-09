from datetime import datetime, timezone
from uuid import uuid4

from app.application.dto.cancel_appointment_request import (
    CancelAppointmentRequest,
)
from app.application.dto.outbox_event import OutboxEvent
from app.application.exceptions.appointment_exceptions import (
    AppointmentNotFoundError,
)
from app.application.interfaces.unit_of_work import UnitOfWork
from app.domain.entities.appointment import Appointment


class CancelAppointmentUseCase:
    """Handle the cancellation of an existing appointment."""

    def __init__(
        self,
        unit_of_work: UnitOfWork,
        correlation_id: str | None = None,
    ) -> None:
        self.unit_of_work = unit_of_work
        self.correlation_id = correlation_id or str(uuid4())

    def execute(
        self,
        request: CancelAppointmentRequest,
        commit: bool = True,
    ) -> Appointment:
        """Retrieve, cancel, and save an appointment."""

        appointment = self.unit_of_work.appointment_repository.get_by_id(
            request.appointment_id
        )

        if appointment is None:
            raise AppointmentNotFoundError(
                f"Appointment {request.appointment_id} was not found"
            )

        try:
            appointment.cancel(
                reason=request.cancellation_reason,
                cancelled_by=request.cancelled_by,
            )

            self.unit_of_work.appointment_repository.save(appointment)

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
                    "appointment_date": appointment.start_at.date().isoformat(),
                    "start_time": appointment.start_at.strftime("%H:%M"),
                    "end_time": appointment.end_at.strftime("%H:%M"),
                    "cancellation_reason": appointment.cancellation_reason,
                    "cancelled_by": (
                        str(appointment.cancelled_by)
                        if appointment.cancelled_by is not None
                        else None
                    ),
                },
            )

            self.unit_of_work.outbox_repository.add(event)

            if commit:
                self.unit_of_work.commit()

            return appointment

        except Exception:
            self.unit_of_work.rollback()
            raise