from __future__ import annotations

from datetime import date, datetime

import pytest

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
from src.domain.user_account import UserAccount
from src.domain.value_objects import (
    AccountStatus,
    DateOfBirth,
    Email,
    FullName,
    PhoneNumber,
    RoleName,
)
from tests.unit.domain.helpers import (
    ACTOR_ID,
    LATER,
    NOW,
    TARGET_ID,
    actor,
    build_account,
    only_event,
    raw_account,
)

NAME = FullName("Alice", "Martin")
EMAIL = Email("Alice@Example.com")


# ----------------------------------------------------------------------- creation


def test_self_provisioned_account_is_an_active_patient() -> None:
    account = UserAccount.provision_self(user_id=TARGET_ID, email=EMAIL, full_name=NAME, now=NOW)

    assert account.role is RoleName.PATIENT
    assert account.roles == frozenset({RoleName.PATIENT})
    assert account.status is AccountStatus.ACTIVE
    assert account.email.value == "alice@example.com"
    assert account.version == 1
    assert account.persisted_version == 0
    assert account.created_at == NOW


def test_self_provisioning_raises_a_created_event_without_actor() -> None:
    account = UserAccount.provision_self(user_id=TARGET_ID, email=EMAIL, full_name=NAME, now=NOW)

    event = only_event(account, UserAccountCreated)

    assert event.aggregate_id == TARGET_ID
    assert event.aggregate_version == 1
    assert event.role == "PATIENT"
    assert event.created_by is None
    assert event.payload()["email"] == "alice@example.com"


def test_pull_events_drains_the_aggregate() -> None:
    account = UserAccount.provision_self(user_id=TARGET_ID, email=EMAIL, full_name=NAME, now=NOW)
    assert len(account.pull_events()) == 1
    assert account.pull_events() == []


def test_creation_requires_a_timezone_aware_timestamp() -> None:
    with pytest.raises(InvalidValueError):
        UserAccount.provision_self(
            user_id=TARGET_ID, email=EMAIL, full_name=NAME, now=datetime(2026, 11, 27, 9, 0)
        )


@pytest.mark.parametrize("role", [RoleName.DOCTOR, RoleName.STAFF])
def test_admin_can_create_doctor_and_staff_accounts(role: RoleName) -> None:
    account = UserAccount.create_by_admin(
        actor=actor(RoleName.ADMIN),
        user_id=TARGET_ID,
        email=EMAIL,
        full_name=NAME,
        role=role,
        now=NOW,
    )

    event = only_event(account, UserAccountCreated)
    assert account.role is role
    assert event.created_by == ACTOR_ID
    assert event.role == role.value


@pytest.mark.parametrize("role", [RoleName.PATIENT, RoleName.ADMIN, RoleName.SUPER_ADMIN])
def test_admin_cannot_create_other_roles(role: RoleName) -> None:
    with pytest.raises(RoleNotAssignableError):
        UserAccount.create_by_admin(
            actor=actor(RoleName.ADMIN),
            user_id=TARGET_ID,
            email=EMAIL,
            full_name=NAME,
            role=role,
            now=NOW,
        )


@pytest.mark.parametrize("actor_role", [RoleName.PATIENT, RoleName.DOCTOR, RoleName.STAFF])
def test_non_admin_cannot_create_accounts(actor_role: RoleName) -> None:
    with pytest.raises(RoleNotAssignableError):
        UserAccount.create_by_admin(
            actor=actor(actor_role),
            user_id=TARGET_ID,
            email=EMAIL,
            full_name=NAME,
            role=RoleName.DOCTOR,
            now=NOW,
        )


@pytest.mark.parametrize("role", list(RoleName))
def test_super_admin_can_create_any_role(role: RoleName) -> None:
    account = UserAccount.create_by_admin(
        actor=actor(RoleName.SUPER_ADMIN),
        user_id=TARGET_ID,
        email=EMAIL,
        full_name=NAME,
        role=role,
        now=NOW,
    )
    assert account.role is role


# ------------------------------------------------------------------ invariants


def test_account_requires_at_least_one_role() -> None:
    with pytest.raises(InvalidValueError):
        raw_account(roles=frozenset())


def test_account_rejects_more_than_one_role_in_v1() -> None:
    with pytest.raises(InvalidValueError):
        raw_account(roles=frozenset({RoleName.PATIENT, RoleName.DOCTOR}))


def test_mark_persisted_synchronises_versions() -> None:
    account = build_account()
    assert account.persisted_version == 0
    account.mark_persisted()
    assert account.persisted_version == account.version == 1


# ---------------------------------------------------------------- update_profile


def test_update_profile_records_only_changed_fields() -> None:
    account = build_account()

    changed = account.update_profile(
        full_name=NAME,
        phone=PhoneNumber("+33 6 12 34 56 78"),
        date_of_birth=DateOfBirth.of(date(1990, 5, 17), today=date(2026, 11, 27)),
        now=LATER,
    )

    event = only_event(account, UserProfileUpdated)
    assert changed is True
    assert event.changed_fields == ("phone", "date_of_birth")
    assert event.aggregate_version == 2
    assert account.updated_at == LATER
    assert account.phone == PhoneNumber("+33612345678")


def test_update_profile_without_change_is_a_noop() -> None:
    account = build_account()

    changed = account.update_profile(
        full_name=NAME, phone=None, date_of_birth=None, now=LATER
    )

    assert changed is False
    assert account.pull_events() == []
    assert account.version == 1
    assert account.updated_at == NOW


def test_update_profile_can_clear_optional_fields() -> None:
    account = build_account()
    account.update_profile(
        full_name=NAME, phone=PhoneNumber("+33612345678"), date_of_birth=None, now=LATER
    )
    account.pull_events()

    account.update_profile(full_name=NAME, phone=None, date_of_birth=None, now=LATER)

    assert account.phone is None
    assert only_event(account, UserProfileUpdated).changed_fields == ("phone",)


def test_deactivated_account_cannot_update_its_profile() -> None:
    account = raw_account(status=AccountStatus.DEACTIVATED)
    with pytest.raises(AccountDeactivatedError):
        account.update_profile(full_name=NAME, phone=None, date_of_birth=None, now=LATER)


# ------------------------------------------------------------------ change_role


def test_admin_promotes_a_patient_to_doctor() -> None:
    account = build_account(RoleName.PATIENT)

    changed = account.change_role(
        new_role=RoleName.DOCTOR, actor=actor(RoleName.ADMIN), now=LATER
    )

    event = only_event(account, UserRoleChanged)
    assert changed is True
    assert account.role is RoleName.DOCTOR
    assert len(account.roles) == 1
    assert (event.previous_role, event.new_role) == ("PATIENT", "DOCTOR")
    assert event.changed_by == ACTOR_ID
    assert event.aggregate_version == 2


@pytest.mark.parametrize("forbidden", [RoleName.ADMIN, RoleName.SUPER_ADMIN])
def test_admin_cannot_grant_privileged_roles(forbidden: RoleName) -> None:
    account = build_account(RoleName.STAFF)
    with pytest.raises(RoleNotAssignableError):
        account.change_role(new_role=forbidden, actor=actor(RoleName.ADMIN), now=LATER)
    assert account.role is RoleName.STAFF
    assert account.pull_events() == []


@pytest.mark.parametrize("privileged", [RoleName.ADMIN, RoleName.SUPER_ADMIN])
def test_admin_cannot_change_the_role_of_a_privileged_account(privileged: RoleName) -> None:
    account = build_account(privileged)
    with pytest.raises(RoleNotAssignableError):
        account.change_role(new_role=RoleName.DOCTOR, actor=actor(RoleName.ADMIN), now=LATER)


def test_super_admin_can_grant_admin() -> None:
    account = build_account(RoleName.STAFF)
    account.change_role(new_role=RoleName.ADMIN, actor=actor(RoleName.SUPER_ADMIN), now=LATER)
    assert account.role is RoleName.ADMIN


def test_an_account_cannot_change_its_own_role() -> None:
    account = build_account(RoleName.SUPER_ADMIN)
    with pytest.raises(RoleNotAssignableError):
        account.change_role(
            new_role=RoleName.PATIENT,
            actor=actor(RoleName.SUPER_ADMIN, user_id=TARGET_ID),
            now=LATER,
        )


def test_deactivated_accounts_cannot_receive_roles() -> None:
    account = raw_account(status=AccountStatus.DEACTIVATED)
    with pytest.raises(AccountDeactivatedError):
        account.change_role(
            new_role=RoleName.DOCTOR, actor=actor(RoleName.SUPER_ADMIN), now=LATER
        )


def test_assigning_the_same_role_is_a_noop() -> None:
    account = build_account(RoleName.DOCTOR)
    changed = account.change_role(
        new_role=RoleName.DOCTOR, actor=actor(RoleName.ADMIN), now=LATER
    )
    assert changed is False
    assert account.pull_events() == []
    assert account.version == 1


@pytest.mark.parametrize("actor_role", [RoleName.PATIENT, RoleName.DOCTOR, RoleName.STAFF])
def test_non_admin_cannot_change_roles(actor_role: RoleName) -> None:
    account = build_account(RoleName.PATIENT)
    with pytest.raises(RoleNotAssignableError):
        account.change_role(new_role=RoleName.DOCTOR, actor=actor(actor_role), now=LATER)


# --------------------------------------------------------- deactivate / reactivate


def test_admin_deactivates_a_doctor() -> None:
    account = build_account(RoleName.DOCTOR)

    changed = account.deactivate(actor=actor(RoleName.ADMIN), now=LATER)

    event = only_event(account, UserDeactivated)
    assert changed is True
    assert account.status is AccountStatus.DEACTIVATED
    assert account.is_active is False
    assert event.deactivated_by == ACTOR_ID
    assert event.aggregate_version == 2


def test_deactivating_twice_is_idempotent() -> None:
    account = build_account(RoleName.DOCTOR)
    account.deactivate(actor=actor(RoleName.ADMIN), now=LATER)
    account.pull_events()

    assert account.deactivate(actor=actor(RoleName.ADMIN), now=LATER) is False
    assert account.pull_events() == []
    assert account.version == 2


def test_an_account_cannot_deactivate_itself() -> None:
    account = build_account(RoleName.SUPER_ADMIN)
    with pytest.raises(ForbiddenOperationError):
        account.deactivate(actor=actor(RoleName.SUPER_ADMIN, user_id=TARGET_ID), now=LATER)


@pytest.mark.parametrize("privileged", [RoleName.ADMIN, RoleName.SUPER_ADMIN])
def test_admin_cannot_deactivate_privileged_accounts(privileged: RoleName) -> None:
    account = build_account(privileged)
    with pytest.raises(ForbiddenOperationError):
        account.deactivate(actor=actor(RoleName.ADMIN), now=LATER)
    assert account.is_active


def test_super_admin_can_deactivate_an_admin() -> None:
    account = build_account(RoleName.ADMIN)
    assert account.deactivate(actor=actor(RoleName.SUPER_ADMIN), now=LATER) is True


@pytest.mark.parametrize("actor_role", [RoleName.PATIENT, RoleName.DOCTOR, RoleName.STAFF])
def test_non_admin_cannot_deactivate(actor_role: RoleName) -> None:
    account = build_account(RoleName.PATIENT)
    with pytest.raises(ForbiddenOperationError):
        account.deactivate(actor=actor(actor_role), now=LATER)


def test_reactivation_restores_an_active_account() -> None:
    account = raw_account(status=AccountStatus.DEACTIVATED)

    changed = account.reactivate(actor=actor(RoleName.ADMIN), now=LATER)

    event = only_event(account, UserReactivated)
    assert changed is True
    assert account.status is AccountStatus.ACTIVE
    assert event.reactivated_by == ACTOR_ID
    assert event.aggregate_version == 4


def test_reactivating_an_active_account_is_a_noop() -> None:
    account = build_account()
    assert account.reactivate(actor=actor(RoleName.ADMIN), now=LATER) is False
    assert account.pull_events() == []


def test_a_pending_account_cannot_be_reactivated() -> None:
    account = raw_account(status=AccountStatus.PENDING)
    with pytest.raises(InvalidStateTransitionError):
        account.reactivate(actor=actor(RoleName.ADMIN), now=LATER)


def test_event_versions_increase_monotonically_across_commands() -> None:
    account = build_account(RoleName.STAFF)
    admin = actor(RoleName.SUPER_ADMIN)

    account.update_profile(
        full_name=FullName("Alicia", "Martin"), phone=None, date_of_birth=None, now=LATER
    )
    account.change_role(new_role=RoleName.DOCTOR, actor=admin, now=LATER)
    account.deactivate(actor=admin, now=LATER)

    assert [event.aggregate_version for event in account.pull_events()] == [2, 3, 4]