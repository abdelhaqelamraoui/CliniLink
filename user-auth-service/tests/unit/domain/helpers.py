from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from src.domain.aggregate import AggregateRoot
from src.domain.events import DomainEvent
from src.domain.user_account import UserAccount
from src.domain.value_objects import AccountStatus, Actor, Email, FullName, RoleName

NOW = datetime(2026, 11, 27, 9, 0, tzinfo=UTC)
LATER = datetime(2026, 11, 27, 10, 0, tzinfo=UTC)

TARGET_ID = UUID("11111111-1111-4111-8111-111111111111")
ACTOR_ID = UUID("22222222-2222-4222-8222-222222222222")
STAFF_ID = UUID("33333333-3333-4333-8333-333333333333")
DOCTOR_A = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1")
DOCTOR_B = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa2")
FACILITY_A = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbb1")


def actor(role: RoleName, user_id: UUID = ACTOR_ID) -> Actor:
    return Actor(user_id=user_id, role=role)


def raw_account(
    *,
    roles: frozenset[RoleName] | None = None,
    status: AccountStatus = AccountStatus.ACTIVE,
    version: int = 3,
    user_id: UUID = TARGET_ID,
) -> UserAccount:
    """Rebuild an account through the constructor, as a repository would."""
    return UserAccount(
        user_id=user_id,
        email=Email("user@example.com"),
        full_name=FullName("Alice", "Martin"),
        phone=None,
        date_of_birth=None,
        roles=roles if roles is not None else frozenset({RoleName.PATIENT}),
        status=status,
        version=version,
        created_at=NOW,
        updated_at=NOW,
    )


def build_account(role: RoleName = RoleName.PATIENT, user_id: UUID = TARGET_ID) -> UserAccount:
    email = Email("user@example.com")
    name = FullName("Alice", "Martin")
    if role is RoleName.PATIENT:
        account = UserAccount.provision_self(
            user_id=user_id, email=email, full_name=name, now=NOW
        )
    else:
        account = UserAccount.create_by_admin(
            actor=actor(RoleName.SUPER_ADMIN, UUID(int=999)),
            user_id=user_id,
            email=email,
            full_name=name,
            role=role,
            now=NOW,
        )
    account.pull_events()
    return account


def only_event[E: DomainEvent](aggregate: AggregateRoot, kind: type[E]) -> E:
    events = aggregate.pull_events()
    assert len(events) == 1
    event = events[0]
    assert isinstance(event, kind)
    return event