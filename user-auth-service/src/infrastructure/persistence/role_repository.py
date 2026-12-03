from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import delete, insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.role import Role
from src.domain.value_objects import Permission, RoleName
from src.infrastructure.persistence.models import PermissionModel, RoleModel, RolePermissionModel


class SqlAlchemyRoleRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_all(self) -> list[Role]:
        role_rows = (
            await self._session.execute(
                select(RoleModel.name, RoleModel.description).order_by(RoleModel.name)
            )
        ).all()
        link_rows = (
            await self._session.execute(
                select(RolePermissionModel.role_name, RolePermissionModel.permission_code)
            )
        ).all()
        grouped: dict[str, set[Permission]] = {}
        for role_name, code in link_rows:
            grouped.setdefault(role_name, set()).add(Permission(code))
        return [
            Role(RoleName(name), description, frozenset(grouped.get(name, set())))
            for name, description in role_rows
        ]

    async def replace_all(self, roles: Sequence[Role]) -> None:
        if roles:
            role_insert = pg_insert(RoleModel).values(
                [{"name": role.name.value, "description": role.description} for role in roles]
            )
            await self._session.execute(
                role_insert.on_conflict_do_update(
                    index_elements=[RoleModel.name],
                    set_={"description": role_insert.excluded.description},
                )
            )

        codes = sorted({permission.code for role in roles for permission in role.permissions})
        if codes:
            await self._session.execute(
                pg_insert(PermissionModel)
                .values([{"code": code} for code in codes])
                .on_conflict_do_nothing()
            )
        # Permissions that left the policy disappear (their links cascade).
        await self._session.execute(
            delete(PermissionModel).where(PermissionModel.code.not_in(codes))
        )

        await self._session.execute(delete(RolePermissionModel))
        links = [
            {"role_name": role.name.value, "permission_code": permission.code}
            for role in roles
            for permission in sorted(role.permissions, key=lambda item: item.code)
        ]
        if links:
            await self._session.execute(insert(RolePermissionModel), links)
        await self._session.flush()
