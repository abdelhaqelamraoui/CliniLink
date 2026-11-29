from __future__ import annotations

from collections.abc import Callable
from datetime import date
from uuid import uuid4

import pytest

from src.application.ports import UnitOfWork
from src.domain.errors import (
    EmailAlreadyRegisteredError,
    InvalidValueError,
    ProfileAlreadyExistsError,
    VersionConflictError,
)
from src.domain.value_objects import (
    AccountStatus,
    Actor,
    DateOfBirth,
    Email,
    FullName,
    PhoneNumber,
    RoleName,
)
from tests.integration.persistence.helpers import LATER, SUPER_ADMIN, new_account

pytestmark = pytest.mark.integration

NewUow = Callable[[], UnitOfWork]


async def test_save_and_reload_roundtrip(new_uow: NewUow) -> None:
    account = new_account(
        phone=PhoneNumber("+33 6 12 34 56 78"),
        date_of_birth=DateOfBirth.of(date(1990, 5, 17), today=date(2026, 11, 29)),
    )
    async with new_uow() as uow:
        await uow.users.save(account)
        await uow.commit()

    async with new_uow() as uow:
        loaded = await uow.users.get(account.id)

    assert loaded is not None
    assert loaded.id == account.id
    assert loaded.email == account.email
    assert loaded.full_name == account.full_name
    assert loaded.phone == account.phone
    assert loaded.date_of_birth == account.date_of_birth
    assert loaded.role is RoleName.PATIENT
    assert loaded.status is AccountStatus.ACTIVE
    assert loaded.version == 1
    assert loaded.persisted_version == 1
    assert loaded.created_at == account.created_at


async def test_save_marks_the_aggregate_as_persisted(new_uow: NewUow) -> None:
    account = new_account()
    async with new_uow() as uow:
        await uow.users.save(account)
        await uow.commit()
    assert account.persisted_version == account.version == 1


async def test_get_unknown_user_returns_none(new_uow: NewUow) -> None:
    async with new_uow() as uow:
        assert await uow.users.get(uuid4()) is None
        assert await uow.users.get_by_email(Email("nobody@example.com")) is None


async def test_get_by_email_is_case_insensitive(new_uow: NewUow) -> None:
    account = new_account(email="alice@example.com")
    async with new_uow() as uow:
        await uow.users.save(account)
        await uow.commit()
    async with new_uow() as uow:
        loaded = await uow.users.get_by_email(Email("ALICE@Example.COM"))
    assert loaded is not None
    assert loaded.id == account.id


async def test_duplicate_email_is_translated(new_uow: NewUow) -> None:
    async with new_uow() as uow:
        await uow.users.save(new_account(email="alice@example.com"))
        await uow.commit()
    with pytest.raises(EmailAlreadyRegisteredError):
        async with new_uow() as uow:
            await uow.users.save(new_account(email="alice@example.com"))


async def test_duplicate_user_id_is_translated(new_uow: NewUow) -> None:
    first = new_account(email="alice@example.com")
    async with new_uow() as uow:
        await uow.users.save(first)
        await uow.commit()
    with pytest.raises(ProfileAlreadyExistsError):
        async with new_uow() as uow:
            await uow.users.save(new_account(email="other@example.com", user_id=first.id))


async def test_profile_update_is_persisted_with_a_new_version(new_uow: NewUow) -> None:
    account = new_account()
    async with new_uow() as uow:
        await uow.users.save(account)
        await uow.commit()

    async with new_uow() as uow:
        loaded = await uow.users.get(account.id)
        assert loaded is not None
        loaded.update_profile(
            full_name=FullName("Alicia", "Martin"),
            phone=PhoneNumber("+33612345678"),
            date_of_birth=None,
            now=LATER,
        )
        await uow.users.save(loaded)
        await uow.commit()

    async with new_uow() as uow:
        reloaded = await uow.users.get(account.id)
    assert reloaded is not None
    assert reloaded.full_name.first_name == "Alicia"
    assert reloaded.phone == PhoneNumber("+33612345678")
    assert reloaded.version == 2
    assert reloaded.updated_at == LATER


async def test_saving_an_unchanged_aggregate_is_a_noop(new_uow: NewUow) -> None:
    account = new_account()
    async with new_uow() as uow:
        await uow.users.save(account)
        await uow.commit()
    async with new_uow() as uow:
        loaded = await uow.users.get(account.id)
        assert loaded is not None
        await uow.users.save(loaded)
        await uow.commit()
        assert loaded.version == 1


async def test_concurrent_modification_raises_version_conflict(new_uow: NewUow) -> None:
    account = new_account()
    async with new_uow() as uow:
        await uow.users.save(account)
        await uow.commit()

    async with new_uow() as first, new_uow() as second:
        copy_a = await first.users.get(account.id)
        copy_b = await second.users.get(account.id)
        assert copy_a is not None
        assert copy_b is not None

        copy_a.update_profile(
            full_name=FullName("Alicia", "Martin"), phone=None, date_of_birth=None, now=LATER
        )
        await first.users.save(copy_a)
        await first.commit()

        copy_b.update_profile(
            full_name=FullName("Alice", "Durand"), phone=None, date_of_birth=None, now=LATER
        )
        with pytest.raises(VersionConflictError):
            await second.users.save(copy_b)


async def test_role_change_replaces_the_stored_role(new_uow: NewUow) -> None:
    account = new_account()
    async with new_uow() as uow:
        await uow.users.save(account)
        await uow.commit()

    async with new_uow() as uow:
        loaded = await uow.users.get(account.id)
        assert loaded is not None
        loaded.change_role(
            new_role=RoleName.DOCTOR,
            actor=Actor(user_id=SUPER_ADMIN.user_id, role=RoleName.ADMIN),
            now=LATER,
        )
        await uow.users.save(loaded)
        await uow.commit()

    async with new_uow() as uow:
        reloaded = await uow.users.get(account.id)
    assert reloaded is not None
    assert reloaded.roles == frozenset({RoleName.DOCTOR})


async def test_status_change_is_persisted(new_uow: NewUow) -> None:
    account = new_account(role=RoleName.DOCTOR)
    async with new_uow() as uow:
        await uow.users.save(account)
        await uow.commit()
    async with new_uow() as uow:
        loaded = await uow.users.get(account.id)
        assert loaded is not None
        loaded.deactivate(actor=SUPER_ADMIN, now=LATER)
        await uow.users.save(loaded)
        await uow.commit()
    async with new_uow() as uow:
        reloaded = await uow.users.get(account.id)
    assert reloaded is not None
    assert reloaded.status is AccountStatus.DEACTIVATED


async def test_leaving_without_commit_rolls_back(new_uow: NewUow) -> None:
    account = new_account()
    async with new_uow() as uow:
        await uow.users.save(account)
    async with new_uow() as uow:
        assert await uow.users.get(account.id) is None


async def test_exception_inside_the_block_rolls_back(new_uow: NewUow) -> None:
    account = new_account()
    with pytest.raises(RuntimeError, match="boom"):
        async with new_uow() as uow:
            await uow.users.save(account)
            raise RuntimeError("boom")
    async with new_uow() as uow:
        assert await uow.users.get(account.id) is None


async def test_using_the_unit_of_work_outside_the_block_fails(new_uow: NewUow) -> None:
    uow = new_uow()
    with pytest.raises(RuntimeError, match="async with"):
        _ = uow.users


# search


async def _seed_three_users(new_uow: NewUow) -> None:
    alice = new_account(email="alice@example.com", first_name="Alice", last_name="Martin")
    bob = new_account(
        email="bob@example.com", first_name="Bob", last_name="Durand", role=RoleName.DOCTOR
    )
    carol = new_account(
        email="carol@example.com", first_name="Carol", last_name="Petit", role=RoleName.STAFF
    )
    carol.deactivate(actor=SUPER_ADMIN, now=LATER)
    async with new_uow() as uow:
        for account in (alice, bob, carol):
            await uow.users.save(account)
        await uow.commit()


async def test_search_by_text(new_uow: NewUow) -> None:
    await _seed_three_users(new_uow)
    async with new_uow() as uow:
        by_first_name = await uow.users.search(text="ali", role=None, status=None, page=1, limit=20)
        by_email = await uow.users.search(text="BOB@", role=None, status=None, page=1, limit=20)
        by_last_name = await uow.users.search(
            text="petit", role=None, status=None, page=1, limit=20
        )
    assert [item.email.value for item in by_first_name.items] == ["alice@example.com"]
    assert [item.email.value for item in by_email.items] == ["bob@example.com"]
    assert [item.email.value for item in by_last_name.items] == ["carol@example.com"]


async def test_search_text_is_escaped(new_uow: NewUow) -> None:
    await _seed_three_users(new_uow)
    async with new_uow() as uow:
        page = await uow.users.search(text="%", role=None, status=None, page=1, limit=20)
    assert page.total == 0


async def test_search_by_role_and_status(new_uow: NewUow) -> None:
    await _seed_three_users(new_uow)
    async with new_uow() as uow:
        doctors = await uow.users.search(
            text=None, role=RoleName.DOCTOR, status=None, page=1, limit=20
        )
        deactivated = await uow.users.search(
            text=None, role=None, status=AccountStatus.DEACTIVATED, page=1, limit=20
        )
    assert [item.email.value for item in doctors.items] == ["bob@example.com"]
    assert [item.email.value for item in deactivated.items] == ["carol@example.com"]
    assert deactivated.items[0].role is RoleName.STAFF


async def test_search_pagination(new_uow: NewUow) -> None:
    await _seed_three_users(new_uow)
    async with new_uow() as uow:
        first = await uow.users.search(text=None, role=None, status=None, page=1, limit=2)
        second = await uow.users.search(text=None, role=None, status=None, page=2, limit=2)
    assert first.total == second.total == 3
    assert len(first.items) == 2
    assert len(second.items) == 1
    all_ids = {item.id for item in (*first.items, *second.items)}
    assert len(all_ids) == 3


@pytest.mark.parametrize(("page", "limit"), [(0, 20), (1, 0), (1, 101), (-1, 20)])
async def test_search_rejects_invalid_pagination(new_uow: NewUow, page: int, limit: int) -> None:
    async with new_uow() as uow:
        with pytest.raises(InvalidValueError):
            await uow.users.search(text=None, role=None, status=None, page=page, limit=limit)
