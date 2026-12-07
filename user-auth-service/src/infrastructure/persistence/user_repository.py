"""SQLAlchemy implementation of UserAccountRepository (Core statements, optimistic locking)."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.errors import (
    EmailAlreadyRegisteredError,
    InvalidValueError,
    ProfileAlreadyExistsError,
    VersionConflictError,
)
from src.domain.repositories import UserPage
from src.domain.user_account import UserAccount
from src.domain.value_objects import (
    AccountStatus,
    DateOfBirth,
    Email,
    FullName,
    PhoneNumber,
    RoleName,
)
from src.infrastructure.persistence.models import UserModel, UserRoleModel

_MAX_PAGE_SIZE = 100
# Arbitrary constant key of the advisory lock that protects "never remove the last SUPER_ADMIN".
_SUPER_ADMIN_GUARD_LOCK = 7_106_001


def _to_domain(model: UserModel, roles: frozenset[RoleName]) -> UserAccount:
    return UserAccount(
        user_id=model.id,
        email=Email(model.email),
        full_name=FullName(model.first_name, model.last_name),
        phone=PhoneNumber(model.phone) if model.phone else None,
        date_of_birth=DateOfBirth(model.date_of_birth) if model.date_of_birth else None,
        roles=roles,
        status=AccountStatus(model.status),
        version=model.version,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


class SqlAlchemyUserAccountRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, user_id: UUID) -> UserAccount | None:
        statement = (
            select(UserModel)
            .where(UserModel.id == user_id)
            .execution_options(populate_existing=True)
        )
        model = (await self._session.execute(statement)).scalar_one_or_none()
        return await self._hydrate_one(model)

    async def get_by_email(self, email: Email) -> UserAccount | None:
        statement = (
            select(UserModel)
            .where(UserModel.email == email.value)
            .execution_options(populate_existing=True)
        )
        model = (await self._session.execute(statement)).scalar_one_or_none()
        return await self._hydrate_one(model)

    async def save(self, account: UserAccount) -> None:
        if account.persisted_version == 0:
            await self._insert(account)
        elif account.version != account.persisted_version:
            await self._update(account)
        account.mark_persisted()

    async def lock_super_admin_guard(self) -> None:
        await self._session.execute(
            sa.text("SELECT pg_advisory_xact_lock(:key)"), {"key": _SUPER_ADMIN_GUARD_LOCK}
        )

    async def search(
        self,
        *,
        text: str | None,
        role: RoleName | None,
        status: AccountStatus | None,
        page: int,
        limit: int,
    ) -> UserPage:
        if page < 1 or not 1 <= limit <= _MAX_PAGE_SIZE:
            raise InvalidValueError("pagination", "page must be >= 1 and limit between 1 and 100")

        conditions: list[sa.ColumnElement[bool]] = []
        if text:
            conditions.append(
                sa.or_(
                    UserModel.email.icontains(text, autoescape=True),
                    UserModel.first_name.icontains(text, autoescape=True),
                    UserModel.last_name.icontains(text, autoescape=True),
                )
            )
        if status is not None:
            conditions.append(UserModel.status == status.value)
        if role is not None:
            conditions.append(
                UserModel.id.in_(
                    select(UserRoleModel.user_id).where(UserRoleModel.role_name == role.value)
                )
            )

        total = await self._session.scalar(
            select(func.count()).select_from(UserModel).where(*conditions)
        )
        statement = (
            select(UserModel)
            .where(*conditions)
            .order_by(UserModel.created_at, UserModel.id)
            .offset((page - 1) * limit)
            .limit(limit)
            .execution_options(populate_existing=True)
        )
        models = (await self._session.execute(statement)).scalars().all()
        roles_by_user = await self._roles_for([model.id for model in models])
        items = tuple(
            _to_domain(model, roles_by_user.get(model.id, frozenset())) for model in models
        )
        return UserPage(items=items, total=total or 0)

    # ------------------------------------------------------------------ internals

    async def _hydrate_one(self, model: UserModel | None) -> UserAccount | None:
        if model is None:
            return None
        roles_by_user = await self._roles_for([model.id])
        return _to_domain(model, roles_by_user.get(model.id, frozenset()))

    async def _roles_for(self, user_ids: Sequence[UUID]) -> dict[UUID, frozenset[RoleName]]:
        result = await self._session.execute(
            select(UserRoleModel.user_id, UserRoleModel.role_name).where(
                UserRoleModel.user_id.in_(user_ids)
            )
        )
        grouped: dict[UUID, set[RoleName]] = {}
        for user_id, role_name in result.all():
            grouped.setdefault(user_id, set()).add(RoleName(role_name))
        return {user_id: frozenset(roles) for user_id, roles in grouped.items()}

    async def _insert(self, account: UserAccount) -> None:
        try:
            await self._session.execute(
                insert(UserModel).values(
                    id=account.id,
                    email=account.email.value,
                    first_name=account.full_name.first_name,
                    last_name=account.full_name.last_name,
                    phone=account.phone.value if account.phone else None,
                    date_of_birth=account.date_of_birth.value if account.date_of_birth else None,
                    status=account.status.value,
                    version=account.version,
                    created_at=account.created_at,
                    updated_at=account.updated_at,
                )
            )
            await self._session.execute(
                insert(UserRoleModel),
                [
                    {
                        "user_id": account.id,
                        "role_name": role.value,
                        "assigned_at": account.updated_at,
                    }
                    for role in account.roles
                ],
            )
            await self._session.flush()
        except IntegrityError as error:
            message = str(error.orig)
            if "uq_users_email" in message:
                raise EmailAlreadyRegisteredError(
                    "an account with this email already exists"
                ) from error
            if "users_pkey" in message:
                raise ProfileAlreadyExistsError("a profile already exists for this user") from error
            raise

    async def _update(self, account: UserAccount) -> None:
        result = await self._session.execute(
            update(UserModel)
            .where(UserModel.id == account.id, UserModel.version == account.persisted_version)
            .values(
                first_name=account.full_name.first_name,
                last_name=account.full_name.last_name,
                phone=account.phone.value if account.phone else None,
                date_of_birth=account.date_of_birth.value if account.date_of_birth else None,
                status=account.status.value,
                version=account.version,
                updated_at=account.updated_at,
            )
            .execution_options(synchronize_session=False)
        )
        if result.rowcount == 0:
            raise VersionConflictError("the account was modified concurrently; reload and retry")
        await self._sync_roles(account)
        await self._session.flush()

    async def _sync_roles(self, account: UserAccount) -> None:
        existing = (await self._roles_for([account.id])).get(account.id, frozenset())
        removed = existing - account.roles
        added = account.roles - existing
        if removed:
            await self._session.execute(
                delete(UserRoleModel).where(
                    UserRoleModel.user_id == account.id,
                    UserRoleModel.role_name.in_([role.value for role in removed]),
                )
            )
        if added:
            await self._session.execute(
                insert(UserRoleModel),
                [
                    {
                        "user_id": account.id,
                        "role_name": role.value,
                        "assigned_at": account.updated_at,
                    }
                    for role in added
                ],
            )
