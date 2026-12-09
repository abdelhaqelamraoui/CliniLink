from datetime import UTC, datetime, time
from uuid import uuid4

import pytest

from app.application.ports.availability_repository import AvailabilityRepository
from app.domain.entities.availability import Availability, DayOfWeek
from app.domain.entities.schedule_version import ScheduleVersion


class FakeAvailabilityRepository(AvailabilityRepository):
    """In-memory test implementation of AvailabilityRepository."""

    def __init__(self) -> None:
        self.rules: dict[tuple[object, object], Availability] = {}
        self.versions: dict[object, list[ScheduleVersion]] = {}

    def get_by_id(self, doctor_id, availability_id):
        return self.rules.get((doctor_id, availability_id))

    def list_by_doctor(self, doctor_id):
        return [
            availability
            for (stored_doctor_id, _), availability in self.rules.items()
            if stored_doctor_id == doctor_id
        ]

    def save(self, doctor_id, availability):
        self.rules[(doctor_id, availability.id)] = availability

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


def create_availability() -> Availability:
    return Availability(
        id=uuid4(),
        day=DayOfWeek.MONDAY,
        start_time=time(9, 0),
        end_time=time(17, 0),
        slot_duration=30,
    )


def test_availability_repository_is_abstract() -> None:
    with pytest.raises(TypeError):
        AvailabilityRepository()


def test_availability_repository_saves_and_retrieves_rule() -> None:
    repository = FakeAvailabilityRepository()
    doctor_id = uuid4()
    availability = create_availability()

    repository.save(doctor_id, availability)

    assert repository.get_by_id(doctor_id, availability.id) == availability


def test_availability_repository_returns_none_for_unknown_rule() -> None:
    repository = FakeAvailabilityRepository()

    assert repository.get_by_id(uuid4(), uuid4()) is None


def test_availability_repository_lists_rules_for_doctor() -> None:
    repository = FakeAvailabilityRepository()
    doctor_id = uuid4()
    availability = create_availability()

    repository.save(doctor_id, availability)

    assert repository.list_by_doctor(doctor_id) == [availability]


def test_availability_repository_does_not_mix_doctors() -> None:
    repository = FakeAvailabilityRepository()
    first_doctor_id = uuid4()
    second_doctor_id = uuid4()
    availability = create_availability()

    repository.save(first_doctor_id, availability)

    assert repository.list_by_doctor(second_doctor_id) == []


def create_schedule_version(
    doctor_id,
    effective_from,
    rules=(),
):
    return ScheduleVersion(
        id=uuid4(),
        doctor_id=doctor_id,
        effective_from=effective_from,
        doctor_timezone="Europe/Paris",
        rules=tuple(rules),
    )


def test_repository_returns_none_when_no_schedule_is_effective():
    repository = FakeAvailabilityRepository()

    result = repository.get_schedule_for(
        uuid4(),
        datetime(2026, 12, 1, tzinfo=UTC),
    )

    assert result is None


def test_repository_returns_latest_effective_schedule():
    repository = FakeAvailabilityRepository()
    doctor_id = uuid4()

    first_version = create_schedule_version(
        doctor_id,
        datetime(2026, 12, 1, tzinfo=UTC),
    )
    second_version = create_schedule_version(
        doctor_id,
        datetime(2027, 1, 1, tzinfo=UTC),
    )

    repository.activate_version(first_version)
    repository.activate_version(second_version)

    result = repository.get_schedule_for(
        doctor_id,
        datetime(2027, 2, 1, tzinfo=UTC),
    )

    assert result == second_version


def test_repository_does_not_return_future_schedule():
    repository = FakeAvailabilityRepository()
    doctor_id = uuid4()

    future_version = create_schedule_version(
        doctor_id,
        datetime(2027, 1, 1, tzinfo=UTC),
    )

    repository.activate_version(future_version)

    result = repository.get_schedule_for(
        doctor_id,
        datetime(2026, 12, 1, tzinfo=UTC),
    )

    assert result is None


def test_repository_lists_schedule_version_history():
    repository = FakeAvailabilityRepository()
    doctor_id = uuid4()

    first_version = create_schedule_version(
        doctor_id,
        datetime(2026, 12, 1, tzinfo=UTC),
    )
    second_version = create_schedule_version(
        doctor_id,
        datetime(2027, 1, 1, tzinfo=UTC),
    )

    repository.activate_version(first_version)
    repository.activate_version(second_version)

    assert repository.list_versions(doctor_id) == [
        first_version,
        second_version,
    ]


def test_repository_rejects_duplicate_schedule_version_id():
    repository = FakeAvailabilityRepository()
    doctor_id = uuid4()

    version = create_schedule_version(
        doctor_id,
        datetime(2026, 12, 1, tzinfo=UTC),
    )

    repository.activate_version(version)

    duplicate = ScheduleVersion(
        id=version.id,
        doctor_id=doctor_id,
        effective_from=datetime(2027, 1, 1, tzinfo=UTC),
        doctor_timezone="Europe/Paris",
        rules=(),
    )

    with pytest.raises(ValueError, match="already exists"):
        repository.activate_version(duplicate)


def test_repository_rejects_duplicate_effective_date():
    repository = FakeAvailabilityRepository()
    doctor_id = uuid4()
    effective_from = datetime(2026, 12, 1, tzinfo=UTC)

    first_version = create_schedule_version(doctor_id, effective_from)
    second_version = create_schedule_version(doctor_id, effective_from)

    repository.activate_version(first_version)

    with pytest.raises(ValueError, match="already exists"):
        repository.activate_version(second_version)
