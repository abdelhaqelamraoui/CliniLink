from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from src.application.ports import AuditEntry, UnitOfWork
from src.domain.role import Role
from src.domain.staff_assignment import StaffAssignment
from src.domain.user_account import UserAccount
from src.domain.value_objects import (
    Actor,
    AssignmentTarget,
    Email,
    FullName,
    RoleName,
    TargetKind,
)

UowFactory = Callable[[], UnitOfWork]

SYSTEM_ACTOR = Actor(
    user_id=UUID("00000000-0000-4000-8000-000000000000"), role=RoleName.SUPER_ADMIN
)


class SeedRefused(Exception):
    """seed-dev was invoked outside the dev environment."""


class SeedConflict(Exception):
    """Existing data contradicts the seed data."""


class BootstrapRefused(Exception):
    """The bootstrap precondition is not met."""


@dataclass(frozen=True, slots=True)
class DevAccountSpec:
    key: str
    user_id: UUID
    email: Email
    full_name: FullName
    role: RoleName


@dataclass(frozen=True, slots=True)
class DevSeedData:
    accounts: tuple[DevAccountSpec, ...]
    staff_assignments: tuple[tuple[UUID, UUID], ...]  # (staff user id, doctor id)


@dataclass(frozen=True, slots=True)
class SeedReport:
    created: tuple[str, ...]
    skipped: tuple[str, ...]
    assignments_created: int


async def sync_role_policy(uow_factory: UowFactory, roles: Sequence[Role]) -> None:
    async with uow_factory() as uow:
        await uow.roles.replace_all(roles)
        await uow.commit()


def _build_account(spec: DevAccountSpec, now: datetime) -> UserAccount:
    if spec.role is RoleName.PATIENT:
        return UserAccount.provision_self(
            user_id=spec.user_id, email=spec.email, full_name=spec.full_name, now=now
        )
    return UserAccount.create_by_admin(
        actor=SYSTEM_ACTOR,
        user_id=spec.user_id,
        email=spec.email,
        full_name=spec.full_name,
        role=spec.role,
        now=now,
    )


async def seed_dev_accounts(
    uow_factory: UowFactory,
    *,
    app_env: str | None,
    data: DevSeedData,
    now: datetime,
) -> SeedReport:
    """Idempotent. Refuses unless app_env is exactly 'dev'."""
    if app_env != "dev":
        raise SeedRefused("seed-dev only runs when APP_ENV=dev")

    correlation_id = f"seed-dev-{uuid4()}"
    created: list[str] = []
    skipped: list[str] = []
    assignments_created = 0

    async with uow_factory() as uow:
        for spec in data.accounts:
            if await uow.users.get(spec.user_id) is not None:
                skipped.append(spec.key)
                continue
            if await uow.users.get_by_email(spec.email) is not None:
                raise SeedConflict(f"the email of '{spec.key}' belongs to a different account")
            account = _build_account(spec, now)
            await uow.users.save(account)
            await uow.outbox.add(account.pull_events(), correlation_id=correlation_id)
            await uow.audit.append(
                AuditEntry(
                    occurred_at=now,
                    actor_id=SYSTEM_ACTOR.user_id,
                    action="dev.seed.account_created",
                    target_type="user",
                    target_id=spec.user_id,
                    correlation_id=correlation_id,
                    details={"key": spec.key, "role": spec.role.value},
                )
            )
            created.append(spec.key)

        for staff_id, doctor_id in data.staff_assignments:
            staff = await uow.users.get(staff_id)
            if staff is None:
                raise SeedConflict("a seeded staff assignment refers to an unknown account")
            assignment: StaffAssignment = await uow.staff_assignments.get(staff_id)
            wanted = assignment.targets | {AssignmentTarget(TargetKind.DOCTOR, doctor_id)}
            if assignment.replace_targets(wanted, actor=SYSTEM_ACTOR, staff=staff, now=now):
                await uow.staff_assignments.save(assignment)
                await uow.outbox.add(assignment.pull_events(), correlation_id=correlation_id)
                await uow.audit.append(
                    AuditEntry(
                        occurred_at=now,
                        actor_id=SYSTEM_ACTOR.user_id,
                        action="dev.seed.staff_assigned",
                        target_type="staff_assignment",
                        target_id=staff_id,
                        correlation_id=correlation_id,
                        details={"target_kind": TargetKind.DOCTOR.value},
                    )
                )
                assignments_created += 1

        await uow.commit()

    return SeedReport(
        created=tuple(created),
        skipped=tuple(skipped),
        assignments_created=assignments_created,
    )


async def bootstrap_super_admin(
    uow_factory: UowFactory,
    *,
    user_id: UUID,
    email: Email,
    full_name: FullName,
    now: datetime,
) -> UUID:
    """Create the FIRST SUPER_ADMIN. ``user_id`` is the account's Keycloak ``sub``.

    Refuses when any SUPER_ADMIN already exists. Domain errors for a taken email or an
    existing id (EmailAlreadyRegistered, ProfileAlreadyExists) propagate to the caller.
    """
    correlation_id = f"bootstrap-{uuid4()}"
    async with uow_factory() as uow:
        existing = await uow.users.search(
            text=None, role=RoleName.SUPER_ADMIN, status=None, page=1, limit=1
        )
        if existing.total > 0:
            raise BootstrapRefused("a SUPER_ADMIN already exists; bootstrap only creates the first")
        account = UserAccount.create_by_admin(
            actor=SYSTEM_ACTOR,
            user_id=user_id,
            email=email,
            full_name=full_name,
            role=RoleName.SUPER_ADMIN,
            now=now,
        )
        await uow.users.save(account)
        await uow.outbox.add(account.pull_events(), correlation_id=correlation_id)
        await uow.audit.append(
            AuditEntry(
                occurred_at=now,
                actor_id=SYSTEM_ACTOR.user_id,
                action="bootstrap.super_admin_created",
                target_type="user",
                target_id=user_id,
                correlation_id=correlation_id,
                details={"role": RoleName.SUPER_ADMIN.value},
            )
        )
        await uow.commit()
    return user_id
