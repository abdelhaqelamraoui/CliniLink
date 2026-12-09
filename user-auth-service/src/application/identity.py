"""Port to the identity provider (Keycloak). The application layer never imports httpx."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from src.domain.value_objects import Email, FullName, RoleName


@dataclass(frozen=True, slots=True)
class IdentityUser:
    user_id: UUID
    email: str
    enabled: bool
    email_verified: bool
    first_name: str = ""
    last_name: str = ""


class IdentityProvider(Protocol):
    """Every method is idempotent except ``create_user`` and ``send_account_setup_email``.

    Failures: ``IdentityProviderUnavailable`` (503), ``UserNotFound``,
    ``EmailAlreadyRegistered`` (create only), ``InvalidValue`` (rejected data).
    """

    async def create_user(self, *, email: Email, full_name: FullName) -> UUID:
        """Create a DISABLED user without a password. Returns its id (= the future ``sub``)."""
        ...

    async def find_user_by_email(self, email: Email) -> IdentityUser | None: ...

    async def get_user(self, user_id: UUID) -> IdentityUser | None: ...

    async def get_roles(self, user_id: UUID) -> frozenset[RoleName]:
        """Effective CliniLink roles (composites included; other realm roles are ignored)."""
        ...

    async def set_single_role(self, user_id: UUID, role: RoleName) -> None:
        """Make ``role`` the user's ONLY direct realm role (removes the default role)."""
        ...

    async def set_enabled(self, user_id: UUID, enabled: bool) -> None: ...

    async def set_name(self, user_id: UUID, full_name: FullName) -> None:
        """Make the identity's first and last name equal to ``full_name``."""
        ...

    async def logout_all_sessions(self, user_id: UUID) -> None: ...

    async def send_account_setup_email(self, user_id: UUID) -> None:
        """E-mail the verify-email and set-password links. Not idempotent."""
        ...

    async def delete_user(self, user_id: UUID) -> None:
        """Unknown users count as already deleted."""
        ...
