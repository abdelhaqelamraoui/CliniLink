from uuid import UUID, uuid4

import pytest

from app.application.ports.pending_schedule_change_repository import (
    PendingScheduleChangeRepository,
)
from app.domain.entities.pending_schedule_change import PendingScheduleChange

from app.domain.entities.schedule_version import ScheduleVersion

class FakePendingScheduleChangeRepository(PendingScheduleChangeRepository):
    def __init__(self) -> None:
        self.changes: dict[UUID, PendingScheduleChange] = {}
        self.activated_versions: dict[UUID, ScheduleVersion] = {}

    def get_by_operation_id(
        self,
        operation_id: UUID,
    ) -> PendingScheduleChange | None:
        return self.changes.get(operation_id)

    def get_pending_by_doctor(
        self,
        doctor_id: UUID,
    ) -> PendingScheduleChange | None:
        return next(
            (
                change
                for change in self.changes.values()
                if change.doctor_id == doctor_id
                and change.status.value != "ACTIVATED"
            ),
            None,
        )

    def save(
        self,
        change: PendingScheduleChange,
        *,
        commit: bool = True,
    ) -> None:
        self.changes[change.operation_id] = change

    def update(
        self,
        change: PendingScheduleChange,
        *,
        commit: bool = True,
    ) -> None:
        self.changes[change.operation_id] = change

    def activate(
        self,
        change: PendingScheduleChange,
        version: ScheduleVersion,
    ) -> None:
        self.changes[change.operation_id] = change
        self.activated_versions[change.operation_id] = version

def test_repository_is_abstract() -> None:
    with pytest.raises(TypeError, match="abstract"):
        PendingScheduleChangeRepository()


def test_repository_declares_all_required_abstract_methods() -> None:
    assert PendingScheduleChangeRepository.__abstractmethods__ == {
    "get_by_operation_id",
    "get_pending_by_doctor",
    "save",
    "update",
    "activate",
    }


def test_concrete_repository_can_be_instantiated() -> None:
    repository = FakePendingScheduleChangeRepository()

    assert isinstance(repository, PendingScheduleChangeRepository)


def test_save_and_retrieve_by_operation_id() -> None:
    repository = FakePendingScheduleChangeRepository()
    operation_id = uuid4()

    # The entity fixture is created in the entity tests; this test
    # verifies the repository contract using a minimal valid entity.
    from datetime import UTC, datetime

    change = PendingScheduleChange(
        operation_id=operation_id,
        doctor_id=uuid4(),
        effective_from=datetime(2027, 1, 1, tzinfo=UTC),
        doctor_timezone="Europe/Paris",
        proposed_rules=(),
    )

    repository.save(change)

    assert repository.get_by_operation_id(operation_id) is change


def test_get_pending_by_doctor_returns_non_activated_change() -> None:
    repository = FakePendingScheduleChangeRepository()
    from datetime import UTC, datetime

    doctor_id = uuid4()
    change = PendingScheduleChange(
        operation_id=uuid4(),
        doctor_id=doctor_id,
        effective_from=datetime(2027, 1, 1, tzinfo=UTC),
        doctor_timezone="Europe/Paris",
        proposed_rules=(),
    )

    repository.save(change)

    assert repository.get_pending_by_doctor(doctor_id) is change


def test_get_pending_by_doctor_returns_none_when_no_change_exists() -> None:
    repository = FakePendingScheduleChangeRepository()

    assert repository.get_pending_by_doctor(uuid4()) is None


def test_update_persists_state_transition() -> None:
    repository = FakePendingScheduleChangeRepository()
    from datetime import UTC, datetime

    change = PendingScheduleChange(
        operation_id=uuid4(),
        doctor_id=uuid4(),
        effective_from=datetime(2027, 1, 1, tzinfo=UTC),
        doctor_timezone="Europe/Paris",
        proposed_rules=(),
    )

    repository.save(change)
    change.mark_conflicts_resolved()
    repository.update(change)

    stored_change = repository.get_by_operation_id(change.operation_id)

    assert stored_change is not None
    assert stored_change.status.value == "CONFLICTS_RESOLVED"
