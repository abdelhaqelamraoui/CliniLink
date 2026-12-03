"""Permission checks. MS1's own database is the authority; the token only says who the caller is."""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping

from src.application.auth import Principal
from src.application.ports import UnitOfWork
from src.domain.errors import AccountDeactivatedError, ForbiddenOperationError
from src.domain.role import Role
from src.domain.value_objects import AccountStatus, Actor, Permission, RoleName

logger = logging.getLogger(__name__)

UowFactory = Callable[[], UnitOfWork]

_DENIED = "you are not allowed to perform this operation"


async def authorize(
    uow_factory: UowFactory,
    policy: Mapping[RoleName, Role],
    principal: Principal,
    permission: Permission,
) -> Actor:
    """Return the acting account, or raise. Deny by default."""
    async with uow_factory() as uow:
        account = await uow.users.get(principal.user_id)

    if account is None:
        logger.warning("permission denied: no MS1 profile (user=%s)", principal.user_id)
        raise ForbiddenOperationError(_DENIED)
    if account.status is AccountStatus.DEACTIVATED:
        raise AccountDeactivatedError("the account is deactivated")
    if account.status is not AccountStatus.ACTIVE:
        raise ForbiddenOperationError(_DENIED)

    role = policy.get(account.role)
    if role is None or not role.allows(permission):
        logger.warning(
            "permission denied: user=%s role=%s permission=%s",
            account.id,
            account.role.value,
            permission.code,
        )
        raise ForbiddenOperationError(_DENIED)
    return Actor(user_id=account.id, role=account.role)
