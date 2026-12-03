from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, ClassVar
from uuid import UUID, uuid4


# Centralizing domain events in a single module
# Helps to maintain consistency and clarity across the application.
@dataclass(frozen=True, kw_only=True)
class DomainEvent:
    event_type: ClassVar[str]

    aggregate_id: UUID
    aggregate_version: int
    occurred_at: datetime
    event_id: UUID = field(default_factory=uuid4)

    def payload(self) -> dict[str, Any]:
        raise NotImplementedError


# Captures important information when a user account is created.
@dataclass(frozen=True, kw_only=True)
class UserAccountCreated(DomainEvent):
    event_type: ClassVar[str] = "UserAccountCreated"

    email: str
    first_name: str
    last_name: str
    role: str
    created_by: UUID | None  # None = self-provisioned

    def payload(self) -> dict[str, Any]:
        return {
            "user_id": str(self.aggregate_id),
            "email": self.email,
            "first_name": self.first_name,
            "last_name": self.last_name,
            "role": self.role,
            "created_by": str(self.created_by) if self.created_by else None,
        }


# Updating a user's profile information
@dataclass(frozen=True, kw_only=True)
class UserProfileUpdated(DomainEvent):
    event_type: ClassVar[str] = "UserProfileUpdated"

    changed_fields: tuple[str, ...]

    def payload(self) -> dict[str, Any]:
        return {"user_id": str(self.aggregate_id), "changed_fields": list(self.changed_fields)}


# Changing a user's role
@dataclass(frozen=True, kw_only=True)
class UserRoleChanged(DomainEvent):
    event_type: ClassVar[str] = "UserRoleChanged"

    previous_role: str
    new_role: str
    changed_by: UUID

    def payload(self) -> dict[str, Any]:
        return {
            "user_id": str(self.aggregate_id),
            "previous_role": self.previous_role,
            "new_role": self.new_role,
            "changed_by": str(self.changed_by),
        }


# Deactivating a user account
@dataclass(frozen=True, kw_only=True)
class UserDeactivated(DomainEvent):
    event_type: ClassVar[str] = "UserDeactivated"

    deactivated_by: UUID

    def payload(self) -> dict[str, Any]:
        return {"user_id": str(self.aggregate_id), "deactivated_by": str(self.deactivated_by)}


# Reactivating a previously deactivated user account
@dataclass(frozen=True, kw_only=True)
class UserReactivated(DomainEvent):
    event_type: ClassVar[str] = "UserReactivated"

    reactivated_by: UUID

    def payload(self) -> dict[str, Any]:
        return {"user_id": str(self.aggregate_id), "reactivated_by": str(self.reactivated_by)}


# Assigning a staff member to a doctor or facility
@dataclass(frozen=True, kw_only=True)
class StaffAssigned(DomainEvent):
    event_type: ClassVar[str] = "StaffAssigned"

    target_kind: str
    target_id: UUID
    assigned_by: UUID

    def payload(self) -> dict[str, Any]:
        return {
            "staff_user_id": str(self.aggregate_id),
            "target_kind": self.target_kind,
            "target_id": str(self.target_id),
            "assigned_by": str(self.assigned_by),
        }


# Removing an existing staff assignment
@dataclass(frozen=True, kw_only=True)
class StaffUnassigned(DomainEvent):
    event_type: ClassVar[str] = "StaffUnassigned"

    target_kind: str
    target_id: UUID
    unassigned_by: UUID

    def payload(self) -> dict[str, Any]:
        return {
            "staff_user_id": str(self.aggregate_id),
            "target_kind": self.target_kind,
            "target_id": str(self.target_id),
            "unassigned_by": str(self.unassigned_by),
        }
