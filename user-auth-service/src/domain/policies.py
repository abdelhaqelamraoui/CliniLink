from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from src.domain.value_objects import RoleName

# Defining all available sets without accidantal modification.
_ALL_ROLES = frozenset(RoleName)

# Defining which roles can assign which other roles.
_ASSIGNABLE_BY: Mapping[RoleName, frozenset[RoleName]] = MappingProxyType(
    {
        RoleName.ADMIN: frozenset({RoleName.DOCTOR, RoleName.STAFF}),
        RoleName.SUPER_ADMIN: _ALL_ROLES,
    }
)
# Defining which roles can manage (change/deactivate/reactivate) which other roles.
_MANAGEABLE_BY: Mapping[RoleName, frozenset[RoleName]] = MappingProxyType(
    {
        RoleName.ADMIN: frozenset({RoleName.PATIENT, RoleName.DOCTOR, RoleName.STAFF}),
        RoleName.SUPER_ADMIN: _ALL_ROLES,
    }
)


# Function to check if an actor can assign a particular role.
def can_assign_role(actor_role: RoleName, target_role: RoleName) -> bool:
    """May an actor with ``actor_role`` create or switch an account to ``target_role``?"""
    return target_role in _ASSIGNABLE_BY.get(actor_role, frozenset())


# Checks which roles can manage (change/deactivate/reactivate) which other roles.
def can_manage_account(actor_role: RoleName, account_role: RoleName) -> bool:
    """May the actor change/deactivate/reactivate an account that holds ``account_role``?"""
    return account_role in _MANAGEABLE_BY.get(actor_role, frozenset())
