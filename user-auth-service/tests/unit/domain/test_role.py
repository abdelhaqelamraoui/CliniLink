from __future__ import annotations

import pytest

from src.domain.errors import InvalidValueError
from src.domain.role import Role, grants
from src.domain.value_objects import Permission, RoleName

READ_SELF = Permission("profile:read:self")
READ_ANY = Permission("user:read:any")


def make_patient() -> Role:
    return Role(RoleName.PATIENT, "Patient", frozenset({READ_SELF}))


def test_role_allows_only_listed_permissions() -> None:
    role = make_patient()
    assert role.allows(READ_SELF)
    assert not role.allows(READ_ANY)


def test_empty_role_denies_everything() -> None:
    assert not Role(RoleName.STAFF, "Staff", frozenset()).allows(READ_SELF)


def test_grants_is_true_when_any_role_lists_the_permission() -> None:
    admin = Role(RoleName.ADMIN, "Admin", frozenset({READ_ANY}))
    assert grants([make_patient(), admin], READ_ANY)


def test_grants_denies_by_default() -> None:
    assert not grants([], READ_SELF)
    assert not grants([make_patient()], READ_ANY)


def test_role_requires_a_description() -> None:
    with pytest.raises(InvalidValueError):
        Role(RoleName.PATIENT, "   ", frozenset())
