from uuid import UUID

from app.application.ports.absence_repository import AbsenceRepository
from app.application.ports.appointment_client import AppointmentClient
from app.application.ports.availability_repository import AvailabilityRepository
from app.application.ports.doctor_repository import DoctorRepository
from app.application.ports.event_publisher import EventPublisher
from app.domain.entities.absence import Absence
from app.domain.entities.availability import Availability
from app.domain.entities.doctor import Doctor
from app.domain.events.doctor_absence_recorded import DoctorAbsenceRecorded
from app.domain.value_objects.doctor_search_criteria import DoctorSearchCriteria
from app.domain.value_objects.money import Money


class DoctorService:
    """Application service for the DoctorService responsibilities in Figure 3.2."""

    def __init__(
        self,
        doctor_repository: DoctorRepository,
        availability_repository: AvailabilityRepository,
        absence_repository: AbsenceRepository,
        appointment_client: AppointmentClient,
        event_publisher: EventPublisher,
    ) -> None:
        self.doctor_repository = doctor_repository
        self.availability_repository = availability_repository
        self.absence_repository = absence_repository
        self.appointment_client = appointment_client
        self.event_publisher = event_publisher

    def search(self, criteria: DoctorSearchCriteria) -> list[Doctor]:
        """Search for doctors matching the supplied criteria."""
        return self.doctor_repository.search(criteria)

    def define_availability(
        self,
        doctor_id: UUID,
        slot: Availability,
    ) -> None:
        """Add a working-hours rule after MS3 handles conflicting appointments."""
        self._get_doctor_or_raise(doctor_id)

        current_rules = self.availability_repository.list_by_doctor(doctor_id)

        if any(rule.id == slot.id for rule in current_rules):
            raise ValueError("availability rule already exists")

        resulting_rules = [*current_rules, slot]

        self.appointment_client.cancel_conflicting_appointments(
            doctor_id,
            resulting_rules,
        )

        self.availability_repository.save(doctor_id, slot)

    def modify_availability(
        self,
        doctor_id: UUID,
        slot: Availability,
    ) -> None:
        """Modify a working-hours rule after MS3 handles conflicting appointments."""
        self._get_doctor_or_raise(doctor_id)

        current_rules = self.availability_repository.list_by_doctor(doctor_id)

        existing_rule = self.availability_repository.get_by_id(
            doctor_id,
            slot.id,
        )

        if existing_rule is None:
            raise LookupError("availability rule not found for this doctor")

        resulting_rules = [
            slot if rule.id == slot.id else rule for rule in current_rules
        ]

        self.appointment_client.cancel_conflicting_appointments(
            doctor_id,
            resulting_rules,
        )

        self.availability_repository.save(doctor_id, slot)

    def set_price(self, doctor_id: UUID, price: Money) -> None:
        """Update a doctor's consultation price."""
        doctor = self._get_doctor_or_raise(doctor_id)
        doctor.consultation_price = price
        self.doctor_repository.save(doctor)

    def record_absence(
        self,
        doctor_id: UUID,
        absence: Absence,
    ) -> None:
        """Record a doctor absence and publish its domain event."""
        self._get_doctor_or_raise(doctor_id)

        self.absence_repository.save(doctor_id, absence)

        event = DoctorAbsenceRecorded(
            doctor_id=doctor_id,
            absence_id=absence.id,
            start_date=absence.start_date,
            end_date=absence.end_date,
            reason=absence.reason,
        )

        self.event_publisher.publish(event)

    def check_ownership(self, doctor_id: UUID, user_id: UUID) -> bool:
        """Check whether the supplied user owns the doctor's profile."""
        doctor = self.doctor_repository.get_by_id(doctor_id)

        return doctor is not None and doctor.user_id == user_id

    def update_rating(
        self,
        doctor_id: UUID,
        average_rating: float,
        rating_count: int,
    ) -> None:
        """Update the rating information associated with a doctor."""
        doctor = self._get_doctor_or_raise(doctor_id)
        doctor.average_rating = average_rating
        doctor.rating_count = rating_count
        self.doctor_repository.save(doctor)

    def _get_doctor_or_raise(self, doctor_id: UUID) -> Doctor:
        doctor = self.doctor_repository.get_by_id(doctor_id)

        if doctor is None:
            raise LookupError("doctor not found")

        return doctor
