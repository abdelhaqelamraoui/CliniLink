from datetime import UTC, datetime, time
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.domain.entities.availability import Availability, DayOfWeek
from app.domain.entities.pending_schedule_change import (
    PendingScheduleChange,
    ScheduleChangeStatus,
)
from app.domain.entities.schedule_version import ScheduleVersion
from app.infrastructure.persistence.availability_repository import (
    SqlAlchemyAvailabilityRepository,
)
from app.infrastructure.persistence.base import Base
from app.infrastructure.persistence.models import (
    AvailabilityRuleModel,
    DoctorModel,
)
from app.infrastructure.persistence.pending_schedule_change_repository import (
    SqlAlchemyPendingScheduleChangeRepository,
)


@pytest.fixture
def session():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db_session:
        doctor = DoctorModel(
            id=uuid4(),
            user_id=uuid4(),
            facility_id=uuid4(),
            name="Test Doctor",
            specialty="General Medicine",
            consultation_price=50.00,
            currency="EUR",
            average_rating=0.0,
            rating_count=0,
        )
        db_session.add(doctor)
        db_session.commit()

        yield db_session, doctor.id

    Base.metadata.drop_all(engine)
    engine.dispose()


def make_rule() -> Availability:
    return Availability(
        id=uuid4(),
        day=DayOfWeek.MONDAY,
        start_time=time(9, 0),
        end_time=time(17, 0),
        slot_duration=30,
    )


def make_version(doctor_id, effective_from, rules=()) -> ScheduleVersion:
    return ScheduleVersion(
        id=uuid4(),
        doctor_id=doctor_id,
        effective_from=effective_from,
        doctor_timezone="Europe/Paris",
        rules=tuple(rules),
    )


def make_pending_change(doctor_id, rules=()) -> PendingScheduleChange:
    return PendingScheduleChange(
        operation_id=uuid4(),
        doctor_id=doctor_id,
        effective_from=datetime(2027, 1, 1, tzinfo=UTC),
        doctor_timezone="Europe/Paris",
        proposed_rules=tuple(rules),
    )


def test_availability_repository_saves_and_lists_rules(session):
    db_session, doctor_id = session
    repository = SqlAlchemyAvailabilityRepository(db_session)
    rule = make_rule()

    repository.save(doctor_id, rule)

    assert repository.get_by_id(doctor_id, rule.id) == rule
    assert repository.list_by_doctor(doctor_id) == [rule]
    assert repository.get_by_id(uuid4(), rule.id) is None


def test_availability_repository_activates_and_retrieves_schedule(session):
    db_session, doctor_id = session
    repository = SqlAlchemyAvailabilityRepository(db_session)
    rule = make_rule()
    version = make_version(
        doctor_id,
        datetime(2026, 12, 1, tzinfo=UTC),
        [rule],
    )

    repository.activate_version(version)

    retrieved = repository.get_schedule_for(
        doctor_id,
        datetime(2026, 12, 15, tzinfo=UTC),
    )

    assert retrieved is not None
    assert retrieved.id == version.id
    assert retrieved.rules == (rule,)
    assert repository.list_versions(doctor_id) == [version]


def test_availability_repository_selects_latest_effective_version(session):
    db_session, doctor_id = session
    repository = SqlAlchemyAvailabilityRepository(db_session)
    first = make_version(doctor_id, datetime(2026, 12, 1, tzinfo=UTC))
    second = make_version(doctor_id, datetime(2027, 1, 1, tzinfo=UTC))

    repository.activate_version(first)
    repository.activate_version(second)

    assert (
        repository.get_schedule_for(
            doctor_id,
            datetime(2026, 12, 15, tzinfo=UTC),
        ).id
        == first.id
    )
    assert (
        repository.get_schedule_for(
            doctor_id,
            datetime(2027, 2, 1, tzinfo=UTC),
        ).id
        == second.id
    )


def test_availability_repository_rejects_duplicate_version_id(session):
    db_session, doctor_id = session
    repository = SqlAlchemyAvailabilityRepository(db_session)
    version = make_version(doctor_id, datetime(2026, 12, 1, tzinfo=UTC))

    repository.activate_version(version)

    duplicate = make_version(doctor_id, datetime(2027, 1, 1, tzinfo=UTC))
    duplicate = ScheduleVersion(
        id=version.id,
        doctor_id=duplicate.doctor_id,
        effective_from=duplicate.effective_from,
        doctor_timezone=duplicate.doctor_timezone,
        rules=(),
    )

    with pytest.raises(ValueError, match="already exists"):
        repository.activate_version(duplicate)


def test_availability_repository_rejects_duplicate_effective_date(session):
    db_session, doctor_id = session
    repository = SqlAlchemyAvailabilityRepository(db_session)
    effective_from = datetime(2026, 12, 1, tzinfo=UTC)

    repository.activate_version(make_version(doctor_id, effective_from))

    with pytest.raises(ValueError, match="already exists"):
        repository.activate_version(make_version(doctor_id, effective_from))


def test_pending_repository_saves_and_retrieves_change(session):
    db_session, doctor_id = session
    repository = SqlAlchemyPendingScheduleChangeRepository(db_session)
    change = make_pending_change(doctor_id, [make_rule()])

    repository.save(change)

    retrieved = repository.get_by_operation_id(change.operation_id)

    assert retrieved is not None
    assert retrieved.operation_id == change.operation_id
    assert retrieved.proposed_rules == change.proposed_rules
    assert retrieved.status == ScheduleChangeStatus.PENDING
    assert repository.get_pending_by_doctor(doctor_id).operation_id == (
        change.operation_id
    )


def test_pending_repository_returns_none_for_unknown_change(session):
    db_session, doctor_id = session
    repository = SqlAlchemyPendingScheduleChangeRepository(db_session)

    assert repository.get_by_operation_id(uuid4()) is None
    assert repository.get_pending_by_doctor(doctor_id) is None


def test_pending_repository_persists_status_transition(session):
    db_session, doctor_id = session
    repository = SqlAlchemyPendingScheduleChangeRepository(db_session)
    change = make_pending_change(doctor_id)

    repository.save(change)
    change.mark_conflicts_resolved()
    repository.update(change)

    retrieved = repository.get_by_operation_id(change.operation_id)

    assert retrieved is not None
    assert retrieved.status == ScheduleChangeStatus.CONFLICTS_RESOLVED


def test_pending_repository_excludes_activated_changes(session):
    db_session, doctor_id = session
    repository = SqlAlchemyPendingScheduleChangeRepository(db_session)
    change = make_pending_change(doctor_id)

    repository.save(change)
    change.mark_conflicts_resolved()
    change.activate()
    repository.update(change)

    assert repository.get_pending_by_doctor(doctor_id) is None


def test_pending_repository_update_rejects_unknown_change(session):
    db_session, doctor_id = session
    repository = SqlAlchemyPendingScheduleChangeRepository(db_session)
    change = make_pending_change(doctor_id)

    with pytest.raises(LookupError, match="not found"):
        repository.update(change)


def test_pending_rules_are_not_stored_as_active_schedule_rules(session):
    db_session, doctor_id = session
    repository = SqlAlchemyPendingScheduleChangeRepository(db_session)
    change = make_pending_change(doctor_id, [make_rule()])

    repository.save(change)

    active_rules = db_session.scalars(
        select(AvailabilityRuleModel).where(
            AvailabilityRuleModel.doctor_id == doctor_id,
            AvailabilityRuleModel.schedule_version_id.is_not(None),
        )
    ).all()
    proposed_rules = db_session.scalars(
        select(AvailabilityRuleModel).where(
            AvailabilityRuleModel.pending_operation_id == change.operation_id,
        )
    ).all()

    assert active_rules == []
    assert len(proposed_rules) == 1


def test_pending_rules_are_excluded_from_active_availability_queries(session):
    db_session, doctor_id = session
    availability_repository = SqlAlchemyAvailabilityRepository(db_session)
    pending_repository = SqlAlchemyPendingScheduleChangeRepository(db_session)
    rule = make_rule()
    change = make_pending_change(doctor_id, [rule])

    pending_repository.save(change)

    assert availability_repository.list_by_doctor(doctor_id) == []
    assert availability_repository.get_by_id(doctor_id, rule.id) is None


def test_pending_repository_replaces_rules_with_reused_ids(session):
    db_session, doctor_id = session
    repository = SqlAlchemyPendingScheduleChangeRepository(db_session)
    original_rule = make_rule()
    change = make_pending_change(doctor_id, [original_rule])
    repository.save(change)

    replacement_rule = Availability(
        id=original_rule.id,
        day=original_rule.day,
        start_time=time(10, 0),
        end_time=time(18, 0),
        slot_duration=60,
    )
    updated_change = PendingScheduleChange(
        operation_id=change.operation_id,
        doctor_id=change.doctor_id,
        effective_from=change.effective_from,
        doctor_timezone=change.doctor_timezone,
        proposed_rules=(replacement_rule,),
        status=change.status,
    )

    repository.update(updated_change)

    retrieved = repository.get_by_operation_id(change.operation_id)
    assert retrieved is not None
    assert retrieved.proposed_rules == (replacement_rule,)
