"""Administrative staff-assignment use cases."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from src.application.ports import AuditEntry, UnitOfWork
from src.domain.errors import UserNotFoundError, VersionConflictError
from src.domain.staff_assignment import StaffAssignment
from src.domain.value_objects import Actor, AssignmentTarget

UowFactory = Callable[[], UnitOfWork]


@dataclass(frozen=True, slots=True)
class StaffAssignmentsView:
    staff_user_id: UUID
    targets: tuple[AssignmentTarget, ...]  # sorted by (kind, id)
    version: int


def _view(assignment: StaffAssignment) -> StaffAssignmentsView:
    return StaffAssignmentsView(
        staff_user_id=assignment.staff_user_id,
        targets=tuple(sorted(assignment.targets)),
        version=assignment.version,
    )


async def get_staff_assignments(uow_factory: UowFactory, staff_id: UUID) -> StaffAssignmentsView:
    async with uow_factory() as uow:
        if await uow.users.get(staff_id) is None:
            raise UserNotFoundError("no account exists with this id")
        assignment = await uow.staff_assignments.get(staff_id)
    return _view(assignment)


async def replace_staff_assignments(
    uow_factory: UowFactory,
    *,
    actor: Actor,
    staff_id: UUID,
    targets: Iterable[AssignmentTarget],
    expected_version: int | None,
    now: datetime,
    correlation_id: str | None,
) -> StaffAssignmentsView:
    """Replace the whole set. Emits one event per added or removed target."""
    async with uow_factory() as uow:
        staff = await uow.users.get(staff_id)
        if staff is None:
            raise UserNotFoundError("no account exists with this id")
        assignment = await uow.staff_assignments.get(staff_id)
        if expected_version is not None and expected_version != assignment.version:
            raise VersionConflictError("the assignments were modified; reload them and retry")

        before = assignment.targets
        changed = assignment.replace_targets(targets, actor=actor, staff=staff, now=now)
        if changed:
            await uow.staff_assignments.save(assignment)
            await uow.outbox.add(assignment.pull_events(), correlation_id=correlation_id)
            await uow.audit.append(
                AuditEntry(
                    occurred_at=now,
                    actor_id=actor.user_id,
                    action="staff.assignments_replaced",
                    target_type="user",
                    target_id=staff_id,
                    correlation_id=correlation_id,
                    details={
                        "added": len(assignment.targets - before),
                        "removed": len(before - assignment.targets),
                        "total": len(assignment.targets),
                    },
                )
            )
            await uow.commit()
        return _view(assignment)
