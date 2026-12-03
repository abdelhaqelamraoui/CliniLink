from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from src.domain.errors import InvalidValueError
from src.domain.value_objects import Permission, RoleName


# Represents a role with its permissions.
@dataclass(frozen=True, slots=True)
class Role:
    name: RoleName
    description: str
    permissions: frozenset[Permission]

    # Validating role description.
    def __post_init__(self) -> None:
        if not self.description.strip():
            raise InvalidValueError("description", "must not be empty")

    # Check if roles allow a specific permission.
    def allows(self, permission: Permission) -> bool:
        return permission in self.permissions


# Deny by default: True only if some role explicitly lists the permission.
def grants(roles: Iterable[Role], permission: Permission) -> bool:
    return any(role.allows(permission) for role in roles)
