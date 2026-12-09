from __future__ import annotations

from collections.abc import Callable

import pytest

from src.application.identity import IdentityProvider
from src.application.ports import UnitOfWork
from src.application.reconciliation import reconcile_identity
from src.domain.errors import IdentityProviderUnavailableError
from src.domain.user_account import UserAccount
from src.domain.value_objects import RoleName
from tests.fakes.identity import FakeIdentityProvider
from tests.integration.persistence.helpers import LATER, SUPER_ADMIN, new_account

pytestmark = pytest.mark.integration

NewUow = Callable[[], UnitOfWork]


async def store(new_uow: NewUow, *accounts: UserAccount) -> None:
    async with new_uow() as uow:
        for account in accounts:
            await uow.users.save(account)
        await uow.commit()


async def reconcile(new_uow: NewUow, fake: FakeIdentityProvider, page_size: int = 100):  # type: ignore[no-untyped-def]
    identity: IdentityProvider = fake
    return await reconcile_identity(new_uow, identity, page_size=page_size)


async def test_accounts_in_sync_are_untouched(new_uow: NewUow) -> None:
    doctor = new_account(email="d@clinilink.test", role=RoleName.DOCTOR)
    await store(new_uow, doctor)
    fake = FakeIdentityProvider()
    fake.add_user(
        doctor.id,
        "d@clinilink.test",
        roles={RoleName.DOCTOR},
        first_name="Alice",
        last_name="Martin",
    )

    report = await reconcile(new_uow, fake)

    assert (report.checked, report.enabled_fixed, report.roles_fixed, report.names_fixed) == (
        1,
        0,
        0,
        0,
    )
    assert "set_enabled" not in fake.calls
    assert "set_single_role" not in fake.calls
    assert "set_name" not in fake.calls


async def test_self_registered_patient_with_default_role_is_in_sync(new_uow: NewUow) -> None:
    patient = new_account(email="p@clinilink.test")
    await store(new_uow, patient)
    fake = FakeIdentityProvider()
    fake.add_user(patient.id, "p@clinilink.test", has_default_role=True)

    report = await reconcile(new_uow, fake)

    assert report.roles_fixed == 0
    assert "set_single_role" not in fake.calls


async def test_active_account_disabled_in_keycloak_is_enabled(new_uow: NewUow) -> None:
    doctor = new_account(email="d@clinilink.test", role=RoleName.DOCTOR)
    await store(new_uow, doctor)
    fake = FakeIdentityProvider()
    fake.add_user(doctor.id, "d@clinilink.test", enabled=False, roles={RoleName.DOCTOR})

    report = await reconcile(new_uow, fake)

    assert report.enabled_fixed == 1
    assert fake.users[doctor.id].enabled is True


async def test_deactivated_account_enabled_in_keycloak_is_disabled_and_logged_out(
    new_uow: NewUow,
) -> None:
    doctor = new_account(email="d@clinilink.test", role=RoleName.DOCTOR)
    doctor.deactivate(actor=SUPER_ADMIN, now=LATER)
    await store(new_uow, doctor)
    fake = FakeIdentityProvider()
    fake.add_user(doctor.id, "d@clinilink.test", enabled=True, roles={RoleName.DOCTOR})
    fake.users[doctor.id].sessions = 2

    report = await reconcile(new_uow, fake)

    assert report.enabled_fixed == 1
    assert fake.users[doctor.id].enabled is False
    assert fake.users[doctor.id].sessions == 0


async def test_wrong_role_is_replaced_by_the_ms1_role(new_uow: NewUow) -> None:
    staff = new_account(email="s@clinilink.test", role=RoleName.STAFF)
    await store(new_uow, staff)
    fake = FakeIdentityProvider()
    fake.add_user(staff.id, "s@clinilink.test", roles={RoleName.ADMIN})

    report = await reconcile(new_uow, fake)

    assert report.roles_fixed == 1
    assert fake.users[staff.id].roles == {RoleName.STAFF}


async def test_a_different_name_is_replaced_by_the_ms1_name(new_uow: NewUow) -> None:
    doctor = new_account(email="d@clinilink.test", role=RoleName.DOCTOR)
    await store(new_uow, doctor)
    fake = FakeIdentityProvider()
    fake.add_user(
        doctor.id, "d@clinilink.test", roles={RoleName.DOCTOR}, first_name="Old", last_name="Name"
    )

    report = await reconcile(new_uow, fake)

    assert report.names_fixed == 1
    keycloak = fake.users[doctor.id]
    assert (keycloak.first_name, keycloak.last_name) == (
        doctor.full_name.first_name,
        doctor.full_name.last_name,
    )


async def test_account_missing_in_keycloak_is_reported(new_uow: NewUow) -> None:
    doctor = new_account(email="d@clinilink.test", role=RoleName.DOCTOR)
    await store(new_uow, doctor)

    report = await reconcile(new_uow, FakeIdentityProvider())

    assert report.missing_in_identity_provider == (doctor.id,)


async def test_every_page_is_checked(new_uow: NewUow) -> None:
    accounts = [new_account(email=f"p{index}@clinilink.test") for index in range(3)]
    await store(new_uow, *accounts)
    fake = FakeIdentityProvider()
    for account in accounts:
        fake.add_user(account.id, account.email.value, has_default_role=True)

    report = await reconcile(new_uow, fake, page_size=2)

    assert report.checked == 3


async def test_unavailable_identity_provider_aborts_the_run(new_uow: NewUow) -> None:
    await store(new_uow, new_account(email="p@clinilink.test"))
    fake = FakeIdentityProvider()
    fake.failures["get_user"] = IdentityProviderUnavailableError("down")

    report = await reconcile(new_uow, fake)

    assert report.aborted is True
    assert report.checked == 1
