from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from uuid import UUID

from src.domain.aggregate import AggregateRoot, require_aware
from src.domain.errors import AccountDeactivatedError, ForbiddenOperationError, InvalidValueError
from src.domain.events import StaffAssigned, StaffUnassigned
from src.domain.user_account import UserAccount
from src.domain.value_objects import AccountStatus, Actor, AssignmentTarget, RoleName

_MAY_ASSIGN = frozenset({RoleName.ADMIN, RoleName.SUPER_ADMIN})


class StaffAssignment(AggregateRoot):
    def __init__(
        self,
        *,
        staff_user_id: UUID,
        targets: Iterable[AssignmentTarget] = (),
        version: int = 0,
    ) -> None:
        super().__init__(version)
        self._staff_user_id = staff_user_id
        self._targets: frozenset[AssignmentTarget] = frozenset(targets)

    @property
    def staff_user_id(self) -> UUID:
        return self._staff_user_id

    @property
    def targets(self) -> frozenset[AssignmentTarget]:
        return self._targets

    """
    Replace the staff member's assignments with a new set of targets.

    Only ADMIN and SUPER_ADMIN actors can manage assignments.
    New assignments require an active account with the STAFF role.
    Existing assignments can always be removed, even if the account
    is deactivated or no longer has the STAFF role.

    Returns:
        True if assignments changed, otherwise False.

    Raises:
        ForbiddenOperation: If the actor is not authorized.
        InvalidValue: If the staff account or requested targets are invalid.
        AccountDeactivated: If new assignments are added to an inactive account.
    """

    def replace_targets(
        self,
        new_targets: Iterable[AssignmentTarget],
        *,
        actor: Actor,
        staff: UserAccount,
        now: datetime,
    ) -> bool:
        """Replace the set of targets. Returns False when nothing changed.

        Clearing (empty set) is always allowed so assignments can be removed
        from a deactivated or re-roled account.
        """
        require_aware(now)
        if actor.role not in _MAY_ASSIGN:
            raise ForbiddenOperationError("the actor may not manage staff assignments")
        if staff.id != self._staff_user_id:
            raise InvalidValueError("staff_user_id", "does not match this assignment set")
        desired = frozenset(new_targets)
        if desired:
            if staff.role is not RoleName.STAFF:
                raise InvalidValueError("staff_user_id", "only STAFF accounts can hold assignments")
            if staff.status is not AccountStatus.ACTIVE:
                raise AccountDeactivatedError("the staff account is not active")

        removed = sorted(self._targets - desired)
        added = sorted(desired - self._targets)
        if not removed and not added:
            return False

        self._targets = desired
        for target in removed:
            self._raise(
                StaffUnassigned(
                    aggregate_id=self._staff_user_id,
                    aggregate_version=self._bump(),
                    occurred_at=now,
                    target_kind=target.kind.value,
                    target_id=target.target_id,
                    unassigned_by=actor.user_id,
                )
            )
        for target in added:
            self._raise(
                StaffAssigned(
                    aggregate_id=self._staff_user_id,
                    aggregate_version=self._bump(),
                    occurred_at=now,
                    target_kind=target.kind.value,
                    target_id=target.target_id,
                    assigned_by=actor.user_id,
                )
            )
        return True
