from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from src.domain.user_account import UserAccount
from src.domain.value_objects import (
    Actor,
    DateOfBirth,
    Email,
    FullName,
    PhoneNumber,
    RoleName,
)

NOW = datetime(2026, 11, 29, 9, 0, tzinfo=UTC)
LATER = datetime(2026, 11, 29, 10, 0, tzinfo=UTC)
SUPER_ADMIN = Actor(user_id=UUID(int=999), role=RoleName.SUPER_ADMIN)


def new_account(
    *,
    email: str = "alice@example.com",
    first_name: str = "Alice",
    last_name: str = "Martin",
    role: RoleName = RoleName.PATIENT,
    user_id: UUID | None = None,
    phone: PhoneNumber | None = None,
    date_of_birth: DateOfBirth | None = None,
) -> UserAccount:
    account_id = user_id or uuid4()
    if role is RoleName.PATIENT:
        return UserAccount.provision_self(
            user_id=account_id,
            email=Email(email),
            full_name=FullName(first_name, last_name),
            phone=phone,
            date_of_birth=date_of_birth,
            now=NOW,
        )
    return UserAccount.create_by_admin(
        actor=SUPER_ADMIN,
        user_id=account_id,
        email=Email(email),
        full_name=FullName(first_name, last_name),
        role=role,
        phone=phone,
        date_of_birth=date_of_birth,
        now=NOW,
    )
