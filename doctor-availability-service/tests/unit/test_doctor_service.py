from datetime import UTC, datetime, time
from decimal import Decimal
from uuid import uuid4

import pytest

from app.application.ports.absence_repository import AbsenceRepository
from app.application.ports.availability_repository import AvailabilityRepository
from app.application.ports.doctor_repository import DoctorRepository
from app.application.services.doctor_service import DoctorService
from app.domain.entities.absence import Absence
from app.domain.entities.availability import Availability, DayOfWeek
from app.domain.entities.doctor import Doctor
from app.domain.entities.schedule_version import ScheduleVersion
from app.domain.events.doctor_absence_recorded import DoctorAbsenceRecorded
from app.domain.value_objects.doctor_search_criteria import DoctorSearchCriteria
from app.domain.value_objects.money import Money


class FakeDoctorRepository(DoctorRepository):
    def __init__(self, doctor: Doctor | None) -> None:
        self.doctor = doctor
        self.saved_doctors: list[Doctor] = []
        self.search_results: list[Doctor] = []
        self.search_criteria = None
        self.paginated_results: list[Doctor] = []
        self.paginated_total = 0
        self.paginated_call = None
        self.versions: dict[object, list[ScheduleVersion]] = {}

    def get_by_id(self, doctor_id):
        if self.doctor is not None and self.doctor.id == doctor_id:
            return self.doctor
        return None

    def get_by_user_id(self, user_id):
        if self.doctor is not None and self.doctor.user_id == user_id:
            return self.doctor
        return None

    def search(self, criteria):
        self.search_criteria = criteria
        return self.search_results

    def search_paginated(self, criteria, page, limit):
        self.paginated_call = (criteria, page, limit)
        return self.paginated_results, self.paginated_total

    def save(self, doctor):
        self.saved_doctors.append(doctor)


class FakeAvailabilityRepository(AvailabilityRepository):
    def __init__(self) -> None:
        self.rules: dict[object, list[Availability]] = {}
        self.saved_rules: list[tuple[object, Availability]] = []
        self.versions: dict[object, list[ScheduleVersion]] = {}

    def get_by_id(self, doctor_id, availability_id):
        return next(
            (
                rule
                for rule in self.rules.get(doctor_id, [])
                if rule.id == availability_id
            ),
            None,
        )

    def list_by_doctor(self, doctor_id):
        return list(self.rules.get(doctor_id, []))

    def save(self, doctor_id, availability):
        self.saved_rules.append((doctor_id, availability))
        rules = self.rules.setdefault(doctor_id, [])
        for index, rule in enumerate(rules):
            if rule.id == availability.id:
                rules[index] = availability
                break
        else:
            rules.append(availability)

    def get_schedule_for(self, doctor_id, at):
        eligible_versions = [
            version
            for version in self.versions.get(doctor_id, [])
            if version.effective_from <= at
        ]

        if not eligible_versions:
            return None

        return max(
            eligible_versions,
            key=lambda version: version.effective_from,
        )

    def list_versions(self, doctor_id):
        return list(self.versions.get(doctor_id, []))

    def activate_version(self, version):
        versions = self.versions.setdefault(version.doctor_id, [])

        if any(existing.id == version.id for existing in versions):
            raise ValueError("schedule version already exists")

        if any(
            existing.effective_from == version.effective_from for existing in versions
        ):
            raise ValueError("schedule version already exists for this date")

        versions.append(version)


class FakeAbsenceRepository(AbsenceRepository):
    def __init__(self) -> None:
        self.saved_absences = []
        self.recorded_events = []

    def get_by_id(self, doctor_id, absence_id):
        return None

    def list_by_doctor(self, doctor_id):
        return []

    def save(self, doctor_id, absence):
        self.saved_absences.append((doctor_id, absence))

    def record_with_event(self, doctor_id, absence, event, correlation_id):
        self.saved_absences.append((doctor_id, absence))
        self.recorded_events.append((event, correlation_id))


@pytest.fixture
def setup_service():
    doctor_id = uuid4()
    user_id = uuid4()

    doctor = Doctor(
        id=doctor_id,
        user_id=user_id,
        facility_id=uuid4(),
        name="Dr Test",
        specialty="Cardiology",
        consultation_price=Money(Decimal("60.00")),
        average_rating=4.5,
        rating_count=10,
    )

    doctor_repository = FakeDoctorRepository(doctor)
    availability_repository = FakeAvailabilityRepository()
    absence_repository = FakeAbsenceRepository()

    service = DoctorService(
        doctor_repository=doctor_repository,
        availability_repository=availability_repository,
        absence_repository=absence_repository,
    )

    return {
        "doctor_id": doctor_id,
        "user_id": user_id,
        "doctor": doctor,
        "doctor_repository": doctor_repository,
        "availability_repository": availability_repository,
        "absence_repository": absence_repository,
        "service": service,
    }


def make_availability(day=DayOfWeek.MONDAY, start=time(9, 0), end=time(12, 0)):
    return Availability(
        id=uuid4(),
        day=day,
        start_time=start,
        end_time=end,
        slot_duration=30,
    )


def test_search_delegates_to_doctor_repository(setup_service):
    context = setup_service
    criteria = DoctorSearchCriteria(
        name="Dr Test",
        specialty="Cardiology",
        location="Paris",
        min_price=Money(Decimal("30.00")),
        max_price=Money(Decimal("100.00")),
        min_rating=4.0,
    )
    expected = [context["doctor"]]
    context["doctor_repository"].search_results = expected

    result = context["service"].search(criteria)

    assert result == expected
    assert context["doctor_repository"].search_criteria == criteria


def test_search_paginated_delegates_to_doctor_repository(setup_service):
    context = setup_service
    criteria = DoctorSearchCriteria(name="Dr Test")
    expected = [context["doctor"]]
    repository = context["doctor_repository"]
    repository.paginated_results = expected
    repository.paginated_total = 12

    result, total = context["service"].search_paginated(
        criteria,
        page=2,
        limit=5,
    )

    assert result == expected
    assert total == 12
    assert repository.paginated_call == (criteria, 2, 5)


def test_define_availability_saves_new_rule(setup_service):
    context = setup_service
    slot = make_availability()

    context["service"].define_availability(context["doctor_id"], slot)

    assert context["availability_repository"].saved_rules == [
        (context["doctor_id"], slot)
    ]


def test_define_availability_rejects_duplicate_id(setup_service):
    context = setup_service
    slot = make_availability()
    context["availability_repository"].rules[context["doctor_id"]] = [slot]

    with pytest.raises(ValueError, match="already exists"):
        context["service"].define_availability(context["doctor_id"], slot)

    assert context["availability_repository"].saved_rules == []


def test_modify_availability_saves_updated_rule(setup_service):
    context = setup_service
    original = make_availability()
    updated = Availability(
        id=original.id,
        day=original.day,
        start_time=time(10, 0),
        end_time=time(13, 0),
        slot_duration=30,
    )
    context["availability_repository"].rules[context["doctor_id"]] = [original]

    context["service"].modify_availability(context["doctor_id"], updated)

    assert context["availability_repository"].saved_rules == [
        (context["doctor_id"], updated)
    ]


def test_modify_availability_rejects_unknown_rule(setup_service):
    context = setup_service
    slot = make_availability()

    with pytest.raises(LookupError, match="not found"):
        context["service"].modify_availability(context["doctor_id"], slot)

    assert context["availability_repository"].saved_rules == []


def test_set_price_updates_and_saves_doctor(setup_service):
    context = setup_service
    new_price = Money(Decimal("75.00"))

    context["service"].set_price(context["doctor_id"], new_price)

    assert context["doctor"].consultation_price == new_price
    assert context["doctor_repository"].saved_doctors == [context["doctor"]]


def test_record_absence_atomically_saves_absence_and_event(setup_service):
    context = setup_service
    absence = Absence(
        id=uuid4(),
        start_date=datetime(2026, 12, 10, 9, 0, tzinfo=UTC),
        end_date=datetime(2026, 12, 10, 17, 0, tzinfo=UTC),
        reason="Annual leave",
    )
    correlation_id = uuid4()

    context["service"].record_absence(
        context["doctor_id"],
        absence,
        correlation_id,
    )

    assert context["absence_repository"].saved_absences == [
        (context["doctor_id"], absence)
    ]

    expected_event = DoctorAbsenceRecorded(
        doctor_id=context["doctor_id"],
        absence_id=absence.id,
        start_date=absence.start_date,
        end_date=absence.end_date,
        reason=absence.reason,
    )
    assert context["absence_repository"].recorded_events == [
        (expected_event, correlation_id)
    ]


def test_check_ownership_returns_true_for_owner(setup_service):
    context = setup_service

    assert context["service"].check_ownership(
        context["doctor_id"],
        context["user_id"],
    )


def test_check_ownership_returns_false_for_another_user(setup_service):
    context = setup_service

    assert not context["service"].check_ownership(
        context["doctor_id"],
        uuid4(),
    )


def test_check_ownership_returns_false_for_missing_doctor(setup_service):
    context = setup_service

    assert not context["service"].check_ownership(uuid4(), context["user_id"])


def test_update_rating_updates_and_saves_doctor(setup_service):
    context = setup_service

    context["service"].update_rating(
        context["doctor_id"],
        average_rating=4.8,
        rating_count=25,
    )

    assert context["doctor"].average_rating == 4.8
    assert context["doctor"].rating_count == 25
    assert context["doctor_repository"].saved_doctors == [context["doctor"]]


def test_service_raises_when_doctor_does_not_exist(setup_service):
    context = setup_service
    context["doctor_repository"].doctor = None

    with pytest.raises(LookupError, match="doctor not found"):
        context["service"].set_price(context["doctor_id"], Money(Decimal("80.00")))

def test_get_doctor_by_user_id_returns_matching_doctor(setup_service):
    context = setup_service

    result = context["service"].get_doctor_by_user_id(
        context["user_id"]
    )

    assert result == context["doctor"]


def test_get_doctor_by_user_id_returns_none_for_unknown_user(setup_service):
    context = setup_service

    result = context["service"].get_doctor_by_user_id(uuid4())

    assert result is None