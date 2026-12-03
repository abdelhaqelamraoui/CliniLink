from __future__ import annotations

import pytest

from src.domain.errors import AccountDeactivatedError, ForbiddenOperationError, InvalidValueError
from src.domain.events import StaffAssigned, StaffUnassigned
from src.domain.staff_assignment import StaffAssignment
from src.domain.value_objects import AssignmentTarget, RoleName, TargetKind
from tests.unit.domain.helpers import (
    ACTOR_ID,
    DOCTOR_A,
    DOCTOR_B,
    FACILITY_A,
    LATER,
    STAFF_ID,
    TARGET_ID,
    actor,
    build_account,
)

DOC_A = AssignmentTarget(TargetKind.DOCTOR, DOCTOR_A)
DOC_B = AssignmentTarget(TargetKind.DOCTOR, DOCTOR_B)
FAC_A = AssignmentTarget(TargetKind.FACILITY, FACILITY_A)
ADMIN = actor(RoleName.ADMIN)


def test_assigning_targets_emits_one_sorted_event_per_target() -> None:
    staff = build_account(RoleName.STAFF, user_id=STAFF_ID)
    assignments = StaffAssignment(staff_user_id=STAFF_ID)

    changed = assignments.replace_targets(
        [FAC_A, DOC_B, DOC_A], actor=ADMIN, staff=staff, now=LATER
    )

    events = assignments.pull_events()
    assert changed is True
    assert assignments.targets == frozenset({DOC_A, DOC_B, FAC_A})
    assert all(isinstance(event, StaffAssigned) for event in events)
    assert [(e.target_kind, e.target_id) for e in events if isinstance(e, StaffAssigned)] == [
        ("DOCTOR", DOCTOR_A),
        ("DOCTOR", DOCTOR_B),
        ("FACILITY", FACILITY_A),
    ]
    assert [event.aggregate_version for event in events] == [1, 2, 3]
    assert {event.aggregate_id for event in events} == {STAFF_ID}


def test_replace_emits_unassigned_before_assigned() -> None:
    staff = build_account(RoleName.STAFF, user_id=STAFF_ID)
    assignments = StaffAssignment(staff_user_id=STAFF_ID, targets=[DOC_A, FAC_A], version=5)

    assignments.replace_targets([DOC_B, FAC_A], actor=ADMIN, staff=staff, now=LATER)

    first, second = assignments.pull_events()
    assert isinstance(first, StaffUnassigned)
    assert (first.target_id, first.unassigned_by, first.aggregate_version) == (
        DOCTOR_A,
        ACTOR_ID,
        6,
    )
    assert isinstance(second, StaffAssigned)
    assert (second.target_id, second.assigned_by, second.aggregate_version) == (
        DOCTOR_B,
        ACTOR_ID,
        7,
    )
    assert assignments.targets == frozenset({DOC_B, FAC_A})


def test_replacing_with_the_same_set_is_a_noop() -> None:
    staff = build_account(RoleName.STAFF, user_id=STAFF_ID)
    assignments = StaffAssignment(staff_user_id=STAFF_ID, targets=[DOC_A], version=2)

    changed = assignments.replace_targets([DOC_A], actor=ADMIN, staff=staff, now=LATER)

    assert changed is False
    assert assignments.pull_events() == []
    assert assignments.version == 2


def test_duplicate_targets_collapse_into_one() -> None:
    staff = build_account(RoleName.STAFF, user_id=STAFF_ID)
    assignments = StaffAssignment(staff_user_id=STAFF_ID)

    assignments.replace_targets([DOC_A, DOC_A], actor=ADMIN, staff=staff, now=LATER)

    assert len(assignments.pull_events()) == 1


@pytest.mark.parametrize("role", [RoleName.PATIENT, RoleName.DOCTOR, RoleName.ADMIN])
def test_only_staff_accounts_can_hold_assignments(role: RoleName) -> None:
    account = build_account(role, user_id=STAFF_ID)
    assignments = StaffAssignment(staff_user_id=STAFF_ID)
    with pytest.raises(InvalidValueError):
        assignments.replace_targets([DOC_A], actor=ADMIN, staff=account, now=LATER)


def test_deactivated_staff_cannot_receive_new_assignments() -> None:
    staff = build_account(RoleName.STAFF, user_id=STAFF_ID)
    staff.deactivate(actor=actor(RoleName.ADMIN), now=LATER)
    assignments = StaffAssignment(staff_user_id=STAFF_ID)
    with pytest.raises(AccountDeactivatedError):
        assignments.replace_targets([DOC_A], actor=ADMIN, staff=staff, now=LATER)


def test_assignments_can_always_be_cleared() -> None:
    staff = build_account(RoleName.STAFF, user_id=STAFF_ID)
    staff.deactivate(actor=actor(RoleName.ADMIN), now=LATER)
    assignments = StaffAssignment(staff_user_id=STAFF_ID, targets=[DOC_A, FAC_A])

    changed = assignments.replace_targets([], actor=ADMIN, staff=staff, now=LATER)

    assert changed is True
    assert assignments.targets == frozenset()
    assert all(isinstance(event, StaffUnassigned) for event in assignments.pull_events())


def test_mismatching_staff_account_is_rejected() -> None:
    other = build_account(RoleName.STAFF, user_id=TARGET_ID)
    assignments = StaffAssignment(staff_user_id=STAFF_ID)
    with pytest.raises(InvalidValueError):
        assignments.replace_targets([DOC_A], actor=ADMIN, staff=other, now=LATER)


@pytest.mark.parametrize("role", [RoleName.PATIENT, RoleName.DOCTOR, RoleName.STAFF])
def test_non_admin_cannot_manage_assignments(role: RoleName) -> None:
    staff = build_account(RoleName.STAFF, user_id=STAFF_ID)
    assignments = StaffAssignment(staff_user_id=STAFF_ID)
    with pytest.raises(ForbiddenOperationError):
        assignments.replace_targets([DOC_A], actor=actor(role), staff=staff, now=LATER)


def test_super_admin_can_manage_assignments() -> None:
    staff = build_account(RoleName.STAFF, user_id=STAFF_ID)
    assignments = StaffAssignment(staff_user_id=STAFF_ID)
    assert assignments.replace_targets(
        [DOC_A], actor=actor(RoleName.SUPER_ADMIN), staff=staff, now=LATER
    )
