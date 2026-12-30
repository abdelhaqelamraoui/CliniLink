from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from app.application import events
from app.application.exceptions.appointment_exceptions import (
    IdempotencyKeyReusedError,
    SlotTakenError,
)
from app.application.exceptions.doctor_unavailable_error import DoctorUnavailableError
from app.application.interfaces.availability_service import AvailabilityService
from app.application.interfaces.unit_of_work import UnitOfWork
from app.application.policy import SchedulingPolicy
from app.domain.entities.appointment import Appointment


@dataclass(frozen=True, slots=True)
class CreateAppointmentRequest:
    patient_id: UUID
    patient_name: str
    doctor_id: UUID
    start_at: datetime  # timezone-aware
    reason: str | None = None
    idempotency_key: str | None = None
    correlation_id: str | None = None


class CreateAppointmentUseCase:
    """Book a slot: check it with doctor-availability-service, store the appointment
    CONFIRMED and publish appointment.booked, in one transaction.

    Double booking is prevented by the database (the active appointments of a doctor
    never overlap): the second of two simultaneous bookings gets SlotTakenError. A
    request repeated with the same Idempotency-Key returns the first appointment, also
    when both arrive at the same moment."""

    def __init__(
        self,
        unit_of_work: UnitOfWork,
        availability_service: AvailabilityService,
        policy: SchedulingPolicy,
    ) -> None:
        self.unit_of_work = unit_of_work
        self.availability_service = availability_service
        self.policy = policy

    def execute(self, request: CreateAppointmentRequest) -> Appointment:
        repo = self.unit_of_work.appointment_repository
        earlier = self._earlier_booking(request)
        if earlier is not None:
            return earlier

        tz = self.policy.clinic_tz
        local = request.start_at.astimezone(tz)
        result = self.availability_service.check_availability(
            request.doctor_id,
            local.date(),
            local.time().replace(second=0, microsecond=0),
        )
        if not result.is_available:
            raise DoctorUnavailableError(
                "This slot cannot be booked.", reason=result.reason or "UNAVAILABLE"
            )

        start = local.replace(second=0, microsecond=0)
        end = datetime.combine(local.date(), result.end_time, tzinfo=tz)
        try:
            appointment = Appointment(
                id=uuid4(),
                patient_id=request.patient_id,
                doctor_id=request.doctor_id,
                facility_id=result.facility_id,
                start_at=start,
                end_at=end,
                price=result.consultation_price,
                patient_name=request.patient_name,
                doctor_name=result.doctor_name,
                specialty=result.specialty,
                facility_name=result.facility_name,
                reason=(request.reason or "").strip() or None,
            )
            repo.add(appointment, request.idempotency_key)
            self.unit_of_work.record_event(
                events.BOOKED,
                appointment,
                events.payload(appointment, tz),
                request.correlation_id,
            )
            self.unit_of_work.commit()
            return appointment
        except IdempotencyKeyReusedError, SlotTakenError:
            self.unit_of_work.rollback()
            # The same request may have been booked since the check above.
            earlier = self._earlier_booking(request)
            if earlier is not None:
                return earlier
            raise
        except Exception:
            self.unit_of_work.rollback()
            raise

    def _earlier_booking(self, request: CreateAppointmentRequest) -> Appointment | None:
        """The appointment already booked with this Idempotency-Key, if any."""
        if not request.idempotency_key:
            return None
        earlier = self.unit_of_work.appointment_repository.get_by_idempotency_key(
            request.patient_id, request.idempotency_key
        )
        if earlier is not None and (
            earlier.doctor_id != request.doctor_id
            or earlier.start_at != request.start_at
        ):
            raise IdempotencyKeyReusedError(
                "This Idempotency-Key was already used for another booking."
            )
        return earlier
