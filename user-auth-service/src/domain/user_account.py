from __future__ import annotations

from datetime import datetime
from uuid import UUID

from src.domain.aggregate import AggregateRoot, require_aware
from src.domain.errors import (
    AccountDeactivatedError,
    ForbiddenOperationError,
    InvalidStateTransitionError,
    InvalidValueError,
    RoleNotAssignableError,
)
from src.domain.events import (
    UserAccountCreated,
    UserDeactivated,
    UserProfileUpdated,
    UserReactivated,
    UserRoleChanged,
)
from src.domain.policies import can_assign_role, can_manage_account
from src.domain.value_objects import (
    AccountStatus,
    Actor,
    DateOfBirth,
    Email,
    FullName,
    PhoneNumber,
    RoleName,
)

_MAX_ROLES_V1 = 1


class UserAccount(AggregateRoot):
    def __init__(
        self,
        *,
        user_id: UUID,
        email: Email,
        full_name: FullName,
        phone: PhoneNumber | None,
        date_of_birth: DateOfBirth | None,
        roles: frozenset[RoleName],
        status: AccountStatus,
        version: int,
        created_at: datetime,
        updated_at: datetime,
    ) -> None:
        super().__init__(version)
        if not roles:
            raise InvalidValueError("roles", "an account must have at least one role")
        if len(roles) > _MAX_ROLES_V1:
            raise InvalidValueError("roles", "only one role per account is supported in v1")
        self._id = user_id
        self._email = email
        self._full_name = full_name
        self._phone = phone
        self._date_of_birth = date_of_birth
        self._roles = roles
        self._status = status
        self._created_at = created_at
        self._updated_at = updated_at

    # ================Factories====================
    # Slef Created accounts always get the patient role.
    @classmethod
    def provision_self(
        cls,
        *,
        user_id: UUID,
        email: Email,
        full_name: FullName,
        now: datetime,
        phone: PhoneNumber | None = None,
        date_of_birth: DateOfBirth | None = None,
    ) -> UserAccount:
        """Just-in-time provisioning from token claims. Always PATIENT."""
        return cls._create(
            user_id=user_id,
            email=email,
            full_name=full_name,
            phone=phone,
            date_of_birth=date_of_birth,
            role=RoleName.PATIENT,
            created_by=None,
            now=now,
        )

    # Accounts created by the admin allowing them to assign roles other than PATIENT.
    @classmethod
    def create_by_admin(
        cls,
        *,
        actor: Actor,
        user_id: UUID,
        email: Email,
        full_name: FullName,
        role: RoleName,
        now: datetime,
        phone: PhoneNumber | None = None,
        date_of_birth: DateOfBirth | None = None,
    ) -> UserAccount:
        if not can_assign_role(actor.role, role):
            raise RoleNotAssignableError("the actor may not create an account with this role")
        return cls._create(
            user_id=user_id,
            email=email,
            full_name=full_name,
            phone=phone,
            date_of_birth=date_of_birth,
            role=role,
            created_by=actor.user_id,
            now=now,
        )

    # Centralized creation logic for both self-provisioned and admin-created accounts.
    # Avoiding duplication and ensuring consistent event emission.
    @classmethod
    def _create(
        cls,
        *,
        user_id: UUID,
        email: Email,
        full_name: FullName,
        phone: PhoneNumber | None,
        date_of_birth: DateOfBirth | None,
        role: RoleName,
        created_by: UUID | None,
        now: datetime,
    ) -> UserAccount:
        require_aware(now)
        account = cls(
            user_id=user_id,
            email=email,
            full_name=full_name,
            phone=phone,
            date_of_birth=date_of_birth,
            roles=frozenset({role}),
            status=AccountStatus.ACTIVE,
            version=0,
            created_at=now,
            updated_at=now,
        )
        account._raise(
            UserAccountCreated(
                aggregate_id=user_id,
                aggregate_version=account._bump(),
                occurred_at=now,
                email=email.value,
                first_name=full_name.first_name,
                last_name=full_name.last_name,
                role=role.value,
                created_by=created_by,
            )
        )
        return account

    # ============== Read Model Properties ==============

    @property
    def id(self) -> UUID:
        return self._id

    @property
    def email(self) -> Email:
        return self._email

    @property
    def full_name(self) -> FullName:
        return self._full_name

    @property
    def phone(self) -> PhoneNumber | None:
        return self._phone

    @property
    def date_of_birth(self) -> DateOfBirth | None:
        return self._date_of_birth

    @property
    def roles(self) -> frozenset[RoleName]:
        return self._roles

    @property
    def role(self) -> RoleName:
        return next(iter(self._roles))

    @property
    def status(self) -> AccountStatus:
        return self._status

    @property
    def is_active(self) -> bool:
        return self._status is AccountStatus.ACTIVE

    @property
    def created_at(self) -> datetime:
        return self._created_at

    @property
    def updated_at(self) -> datetime:
        return self._updated_at

    # ============== Modification Methods ==============

    def update_profile(
        self,
        *,
        full_name: FullName,
        phone: PhoneNumber | None,
        date_of_birth: DateOfBirth | None,
        now: datetime,
    ) -> bool:
        """Replace the editable fields (PUT semantics). The email is never editable."""
        require_aware(now)
        self._require_not_deactivated()
        changed: list[str] = []
        if full_name != self._full_name:
            changed.append("full_name")
        if phone != self._phone:
            changed.append("phone")
        if date_of_birth != self._date_of_birth:
            changed.append("date_of_birth")
        if not changed:
            return False
        self._full_name = full_name
        self._phone = phone
        self._date_of_birth = date_of_birth
        self._updated_at = now
        self._raise(
            UserProfileUpdated(
                aggregate_id=self._id,
                aggregate_version=self._bump(),
                occurred_at=now,
                changed_fields=tuple(changed),
            )
        )
        return True

    def change_role(self, *, new_role: RoleName, actor: Actor, now: datetime) -> bool:
        """Replace the single role. Returns False when nothing changed."""
        require_aware(now)
        if actor.user_id == self._id:
            raise RoleNotAssignableError("an account cannot change its own role")
        if not can_assign_role(actor.role, new_role):
            raise RoleNotAssignableError("the actor may not assign this role")
        if not can_manage_account(actor.role, self.role):
            raise RoleNotAssignableError("the actor may not change the role of this account")
        self._require_not_deactivated()
        if new_role is self.role:
            return False
        previous = self.role
        self._roles = frozenset({new_role})
        self._updated_at = now
        self._raise(
            UserRoleChanged(
                aggregate_id=self._id,
                aggregate_version=self._bump(),
                occurred_at=now,
                previous_role=previous.value,
                new_role=new_role.value,
                changed_by=actor.user_id,
            )
        )
        return True

    def deactivate(self, *, actor: Actor, now: datetime) -> bool:
        require_aware(now)
        self._require_may_manage(actor)
        if self._status is AccountStatus.DEACTIVATED:
            return False
        self._status = AccountStatus.DEACTIVATED
        self._updated_at = now
        self._raise(
            UserDeactivated(
                aggregate_id=self._id,
                aggregate_version=self._bump(),
                occurred_at=now,
                deactivated_by=actor.user_id,
            )
        )
        return True

    def reactivate(self, *, actor: Actor, now: datetime) -> bool:
        require_aware(now)
        self._require_may_manage(actor)
        if self._status is AccountStatus.ACTIVE:
            return False
        if self._status is AccountStatus.PENDING:
            raise InvalidStateTransitionError("a pending account cannot be reactivated")
        self._status = AccountStatus.ACTIVE
        self._updated_at = now
        self._raise(
            UserReactivated(
                aggregate_id=self._id,
                aggregate_version=self._bump(),
                occurred_at=now,
                reactivated_by=actor.user_id,
            )
        )
        return True

    # ============= Invariant Checks ==============
    # Deactivated accounts cannot undergo modifications.
    def _require_not_deactivated(self) -> None:
        if self._status is AccountStatus.DEACTIVATED:
            raise AccountDeactivatedError("the account is deactivated")

    # Encapsulation of the logic to determine if an actor can manage (deactivate/reactivate) this account.
    def _require_may_manage(self, actor: Actor) -> None:
        if actor.user_id == self._id:
            raise ForbiddenOperationError("an account cannot deactivate or reactivate itself")
        if not can_manage_account(actor.role, self.role):
            raise ForbiddenOperationError("the actor may not manage this account")
