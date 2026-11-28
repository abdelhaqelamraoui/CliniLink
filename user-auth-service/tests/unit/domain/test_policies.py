from __future__ import annotations

import pytest

from src.domain.policies import can_assign_role, can_manage_account
from src.domain.value_objects import RoleName

NON_ADMIN_ROLES = [RoleName.PATIENT, RoleName.DOCTOR, RoleName.STAFF]


@pytest.mark.parametrize("target", list(RoleName))
def test_super_admin_can_assign_every_role(target: RoleName) -> None:
    assert can_assign_role(RoleName.SUPER_ADMIN, target)


@pytest.mark.parametrize("target", [RoleName.DOCTOR, RoleName.STAFF])
def test_admin_can_assign_doctor_and_staff(target: RoleName) -> None:
    assert can_assign_role(RoleName.ADMIN, target)


@pytest.mark.parametrize("target", [RoleName.PATIENT, RoleName.ADMIN, RoleName.SUPER_ADMIN])
def test_admin_cannot_assign_other_roles(target: RoleName) -> None:
    assert not can_assign_role(RoleName.ADMIN, target)


@pytest.mark.parametrize("actor_role", NON_ADMIN_ROLES)
@pytest.mark.parametrize("target", list(RoleName))
def test_non_admins_cannot_assign_anything(actor_role: RoleName, target: RoleName) -> None:
    assert not can_assign_role(actor_role, target)


@pytest.mark.parametrize("account_role", list(RoleName))
def test_super_admin_manages_every_account(account_role: RoleName) -> None:
    assert can_manage_account(RoleName.SUPER_ADMIN, account_role)


@pytest.mark.parametrize("account_role", NON_ADMIN_ROLES)
def test_admin_manages_non_privileged_accounts(account_role: RoleName) -> None:
    assert can_manage_account(RoleName.ADMIN, account_role)


@pytest.mark.parametrize("account_role", [RoleName.ADMIN, RoleName.SUPER_ADMIN])
def test_admin_does_not_manage_privileged_accounts(account_role: RoleName) -> None:
    assert not can_manage_account(RoleName.ADMIN, account_role)


@pytest.mark.parametrize("actor_role", NON_ADMIN_ROLES)
@pytest.mark.parametrize("account_role", list(RoleName))
def test_non_admins_manage_nothing(actor_role: RoleName, account_role: RoleName) -> None:
    assert not can_manage_account(actor_role, account_role)
