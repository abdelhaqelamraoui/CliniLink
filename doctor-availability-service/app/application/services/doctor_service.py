from uuid import UUID

from app.application.ports.absence_repository import AbsenceRepository
from app.application.ports.availability_repository import AvailabilityRepository
from app.application.ports.doctor_repository import DoctorRepository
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
        availability_repository: AvailabilityRepository | None = None,
        absence_repository: AbsenceRepository | None = None,
    ) -> None:
        self.doctor_repository = doctor_repository
        self.availability_repository = availability_repository
        self.absence_repository = absence_repository

    def search(self, criteria: DoctorSearchCriteria) -> list[Doctor]:
        """Search for doctors matching the supplied criteria."""
        return self.doctor_repository.search(criteria)

    def search_paginated(
        self,
        criteria: DoctorSearchCriteria,
        page: int,
        limit: int,
    ) -> tuple[list[Doctor], int]:
        """Search for doctors and return one page with the total count."""
        return self.doctor_repository.search_paginated(criteria, page, limit)

    def get_doctor(self, doctor_id: UUID) -> Doctor:
        """Retrieve a doctor or raise when the profile does not exist."""
        return self._get_doctor_or_raise(doctor_id)

    def get_doctor_by_user_id(self, user_id: UUID) -> Doctor | None:
        """Retrieve a doctor by the associated user ID."""
        return self.doctor_repository.get_by_user_id(user_id)

    def define_availability(
        self,
        doctor_id: UUID,
        slot: Availability,
    ) -> None:
        """Persist a new rule after schedule-change approval."""
        repository = self._require_availability_repository()
        self._get_doctor_or_raise(doctor_id)

        current_rules = repository.list_by_doctor(doctor_id)

        if any(rule.id == slot.id for rule in current_rules):
            raise ValueError("availability rule already exists")

        repository.save(doctor_id, slot)

    def modify_availability(
        self,
        doctor_id: UUID,
        slot: Availability,
    ) -> None:
        """Persist a modified rule after schedule-change approval."""
        repository = self._require_availability_repository()
        self._get_doctor_or_raise(doctor_id)

        existing_rule = repository.get_by_id(doctor_id, slot.id)

        if existing_rule is None:
            raise LookupError("availability rule not found for this doctor")

        repository.save(doctor_id, slot)

    def set_price(self, doctor_id: UUID, price: Money) -> None:
        """Update a doctor's consultation price."""
        doctor = self._get_doctor_or_raise(doctor_id)
        doctor.consultation_price = price
        self.doctor_repository.save(doctor)

    def record_absence(
        self,
        doctor_id: UUID,
        absence: Absence,
        correlation_id: UUID,
    ) -> None:
        """Record an absence and its event atomically through the repository."""
        repository = self._require_absence_repository()
        self._get_doctor_or_raise(doctor_id)

        event = DoctorAbsenceRecorded(
            doctor_id=doctor_id,
            absence_id=absence.id,
            start_date=absence.start_date,
            end_date=absence.end_date,
            reason=absence.reason,
        )

        repository.record_with_event(
            doctor_id=doctor_id,
            absence=absence,
            event=event,
            correlation_id=correlation_id,
        )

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

    def _require_availability_repository(self) -> AvailabilityRepository:
        if self.availability_repository is None:
            raise RuntimeError("Availability repository is not configured")
        return self.availability_repository

    def _require_absence_repository(self) -> AbsenceRepository:
        if self.absence_repository is None:
            raise RuntimeError("Absence repository is not configured")
        return self.absence_repository

    def _get_doctor_or_raise(self, doctor_id: UUID) -> Doctor:
        doctor = self.doctor_repository.get_by_id(doctor_id)

        if doctor is None:
            raise LookupError("doctor not found")

        return doctor
