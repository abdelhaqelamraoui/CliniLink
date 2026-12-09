"""In-memory IdentityProvider with Keycloak's relevant behaviour and failure injection."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from uuid import UUID, uuid4

from src.application.identity import IdentityUser
from src.domain.errors import EmailAlreadyRegisteredError, UserNotFoundError
from src.domain.value_objects import Email, FullName, RoleName


@dataclass
class FakeIdentity:
    email: str
    enabled: bool = False
    email_verified: bool = False
    roles: set[RoleName] = field(default_factory=set)
    has_default_role: bool = True  # Keycloak gives every new user default-roles (-> PATIENT)
    sessions: int = 0
    first_name: str = ""
    last_name: str = ""


class FakeIdentityProvider:
    def __init__(self) -> None:
        self.users: dict[UUID, FakeIdentity] = {}
        self.calls: list[str] = []
        self.failures: dict[str, Exception] = {}  # method name -> exception to raise
        self.hooks: dict[str, Callable[[], Awaitable[None]]] = {}  # run when a method starts

    def add_user(
        self,
        user_id: UUID,
        email: str,
        *,
        enabled: bool = True,
        roles: set[RoleName] | None = None,
        has_default_role: bool = False,
        first_name: str = "",
        last_name: str = "",
    ) -> None:
        self.users[user_id] = FakeIdentity(
            email=email,
            enabled=enabled,
            roles=roles or set(),
            has_default_role=has_default_role,
            first_name=first_name,
            last_name=last_name,
        )

    async def _enter(self, name: str) -> None:
        self.calls.append(name)
        hook = self.hooks.get(name)
        if hook is not None:
            await hook()
        if name in self.failures:
            raise self.failures[name]

    def _get(self, user_id: UUID) -> FakeIdentity:
        if user_id not in self.users:
            raise UserNotFoundError("the identity does not exist")
        return self.users[user_id]

    @staticmethod
    def _to_user(user_id: UUID, user: FakeIdentity) -> IdentityUser:
        return IdentityUser(
            user_id, user.email, user.enabled, user.email_verified, user.first_name, user.last_name
        )

    async def create_user(self, *, email: Email, full_name: FullName) -> UUID:
        await self._enter("create_user")
        if any(user.email == email.value for user in self.users.values()):
            raise EmailAlreadyRegisteredError("an identity with this email already exists")
        user_id = uuid4()
        self.users[user_id] = FakeIdentity(
            email=email.value, first_name=full_name.first_name, last_name=full_name.last_name
        )
        return user_id

    async def find_user_by_email(self, email: Email) -> IdentityUser | None:
        await self._enter("find_user_by_email")
        for user_id, user in self.users.items():
            if user.email == email.value:
                return self._to_user(user_id, user)
        return None

    async def get_user(self, user_id: UUID) -> IdentityUser | None:
        await self._enter("get_user")
        user = self.users.get(user_id)
        return None if user is None else self._to_user(user_id, user)

    async def get_roles(self, user_id: UUID) -> frozenset[RoleName]:
        await self._enter("get_roles")
        user = self._get(user_id)
        effective = set(user.roles)
        if user.has_default_role:
            effective.add(RoleName.PATIENT)
        return frozenset(effective)

    async def set_single_role(self, user_id: UUID, role: RoleName) -> None:
        await self._enter("set_single_role")
        user = self._get(user_id)
        user.roles = {role}
        user.has_default_role = False

    async def set_enabled(self, user_id: UUID, enabled: bool) -> None:
        await self._enter("set_enabled")
        self._get(user_id).enabled = enabled

    async def set_name(self, user_id: UUID, full_name: FullName) -> None:
        await self._enter("set_name")
        user = self._get(user_id)
        user.first_name, user.last_name = full_name.first_name, full_name.last_name

    async def logout_all_sessions(self, user_id: UUID) -> None:
        await self._enter("logout_all_sessions")
        self._get(user_id).sessions = 0

    async def send_account_setup_email(self, user_id: UUID) -> None:
        await self._enter("send_account_setup_email")
        self._get(user_id)

    async def delete_user(self, user_id: UUID) -> None:
        await self._enter("delete_user")
        self.users.pop(user_id, None)
