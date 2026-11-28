
from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from src.domain.value_objects import RoleName

# Define all available roles without allowing accidental modification.
_ALL_ROLES: frozenset[RoleName] = frozenset(RoleName)

# Define which roles can assign which other roles.
_ASSIGNABLE_BY: Mapping[RoleName, frozenset[RoleName]] = MappingProxyType(
    {
        RoleName.ADMIN: frozenset[RoleName]({RoleName.DOCTOR, RoleName.STAFF}),
        RoleName.SUPER_ADMIN: _ALL_ROLES,
    }
)

# Define which roles can manage other accounts.
_MANAGEABLE_BY: Mapping[RoleName, frozenset[RoleName]] = MappingProxyType(
    {
        RoleName.ADMIN: frozenset[RoleName](
            {RoleName.PATIENT, RoleName.DOCTOR, RoleName.STAFF}
        ),
        RoleName.SUPER_ADMIN: _ALL_ROLES,
    }
)


def can_assign_role(actor_role: RoleName, target_role: RoleName) -> bool:
    """Check whether an actor can assign a particular role."""
    return target_role in _ASSIGNABLE_BY.get(actor_role, frozenset[RoleName]())


def can_manage_account(actor_role: RoleName, account_role: RoleName) -> bool:
    """Check whether an actor can manage an account with the given role."""
    return account_role in _MANAGEABLE_BY.get(actor_role, frozenset[RoleName]())
