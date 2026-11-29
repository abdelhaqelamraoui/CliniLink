from __future__ import annotations

from collections.abc import Callable
from uuid import uuid4

import pytest

from src.application.ports import UnitOfWork
from src.domain.errors import UserNotFoundError, VersionConflictError
from src.domain.user_account import UserAccount
from src.domain.value_objects import AssignmentTarget, RoleName, TargetKind
from tests.integration.persistence.helpers import LATER, SUPER_ADMIN, new_account

pytestmark = pytest.mark.integration

NewUow = Callable[[], UnitOfWork]

DOC_A = AssignmentTarget(TargetKind.DOCTOR, uuid4())
DOC_B = AssignmentTarget(TargetKind.DOCTOR, uuid4())
FAC_A = AssignmentTarget(TargetKind.FACILITY, uuid4())


async def _saved_staff(new_uow: NewUow, email: str = "staff@example.com") -> UserAccount:
    staff = new_account(email=email, role=RoleName.STAFF)
    async with new_uow() as uow:
        await uow.users.save(staff)
        await uow.commit()
    return staff


async def test_unknown_staff_user_yields_an_empty_aggregate(new_uow: NewUow) -> None:
    async with new_uow() as uow:
        assignment = await uow.staff_assignments.get(uuid4())
    assert assignment.targets == frozenset()
    assert assignment.version == assignment.persisted_version == 0


async def test_assign_and_reload(new_uow: NewUow) -> None:
    staff = await _saved_staff(new_uow)
    async with new_uow() as uow:
        assignment = await uow.staff_assignments.get(staff.id)
        assignment.replace_targets([DOC_A, FAC_A], actor=SUPER_ADMIN, staff=staff, now=LATER)
        await uow.staff_assignments.save(assignment)
        await uow.commit()

    async with new_uow() as uow:
        loaded = await uow.staff_assignments.get(staff.id)
    assert loaded.targets == frozenset({DOC_A, FAC_A})
    assert loaded.version == loaded.persisted_version == 2  # one version per event


async def test_replace_removes_and_adds_targets(new_uow: NewUow) -> None:
    staff = await _saved_staff(new_uow)
    async with new_uow() as uow:
        assignment = await uow.staff_assignments.get(staff.id)
        assignment.replace_targets([DOC_A, FAC_A], actor=SUPER_ADMIN, staff=staff, now=LATER)
        await uow.staff_assignments.save(assignment)
        await uow.commit()

    async with new_uow() as uow:
        assignment = await uow.staff_assignments.get(staff.id)
        assignment.replace_targets([DOC_B, FAC_A], actor=SUPER_ADMIN, staff=staff, now=LATER)
        await uow.staff_assignments.save(assignment)
        await uow.commit()

    async with new_uow() as uow:
        loaded = await uow.staff_assignments.get(staff.id)
    assert loaded.targets == frozenset({DOC_B, FAC_A})
    assert loaded.version == 4


async def test_saving_an_unchanged_assignment_is_a_noop(new_uow: NewUow) -> None:
    staff = await _saved_staff(new_uow)
    async with new_uow() as uow:
        assignment = await uow.staff_assignments.get(staff.id)
        assert assignment.replace_targets([], actor=SUPER_ADMIN, staff=staff, now=LATER) is False
        await uow.staff_assignments.save(assignment)
        await uow.commit()
    async with new_uow() as uow:
        loaded = await uow.staff_assignments.get(staff.id)
    assert loaded.version == 0


async def test_concurrent_changes_raise_version_conflict(new_uow: NewUow) -> None:
    staff = await _saved_staff(new_uow)
    async with new_uow() as uow:
        assignment = await uow.staff_assignments.get(staff.id)
        assignment.replace_targets([DOC_A], actor=SUPER_ADMIN, staff=staff, now=LATER)
        await uow.staff_assignments.save(assignment)
        await uow.commit()

    async with new_uow() as first, new_uow() as second:
        copy_a = await first.staff_assignments.get(staff.id)
        copy_b = await second.staff_assignments.get(staff.id)
        copy_a.replace_targets([DOC_A, DOC_B], actor=SUPER_ADMIN, staff=staff, now=LATER)
        await first.staff_assignments.save(copy_a)
        await first.commit()

        copy_b.replace_targets([FAC_A], actor=SUPER_ADMIN, staff=staff, now=LATER)
        with pytest.raises(VersionConflictError):
            await second.staff_assignments.save(copy_b)


async def test_first_assignments_for_an_unknown_staff_user_are_rejected(new_uow: NewUow) -> None:
    ghost = new_account(email="ghost@example.com", role=RoleName.STAFF)  # never saved
    with pytest.raises(UserNotFoundError):
        async with new_uow() as uow:
            assignment = await uow.staff_assignments.get(ghost.id)
            assignment.replace_targets([DOC_A], actor=SUPER_ADMIN, staff=ghost, now=LATER)
            await uow.staff_assignments.save(assignment)


async def test_list_all_returns_only_staff_with_targets(new_uow: NewUow) -> None:
    busy = await _saved_staff(new_uow, "busy@example.com")
    cleared = await _saved_staff(new_uow, "cleared@example.com")
    async with new_uow() as uow:
        for staff, targets in ((busy, [DOC_A, FAC_A]), (cleared, [DOC_B])):
            assignment = await uow.staff_assignments.get(staff.id)
            assignment.replace_targets(targets, actor=SUPER_ADMIN, staff=staff, now=LATER)
            await uow.staff_assignments.save(assignment)
        await uow.commit()

    async with new_uow() as uow:
        assignment = await uow.staff_assignments.get(cleared.id)
        assignment.replace_targets([], actor=SUPER_ADMIN, staff=cleared, now=LATER)
        await uow.staff_assignments.save(assignment)
        await uow.commit()

    async with new_uow() as uow:
        snapshot = await uow.staff_assignments.list_all()
    assert [item.staff_user_id for item in snapshot] == [busy.id]
    assert snapshot[0].targets == frozenset({DOC_A, FAC_A})
