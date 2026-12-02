from __future__ import annotations

from uuid import UUID, uuid4

import httpx
import pytest

from src.domain.errors import (
    EmailAlreadyRegisteredError,
    IdentityProviderUnavailableError,
    UserNotFoundError,
)
from src.domain.value_objects import Email, FullName, RoleName
from src.infrastructure.identity.keycloak_admin import (
    KeycloakAdminConfig,
    KeycloakAdminIdentityProvider,
)

pytestmark = pytest.mark.integration


def unique_email() -> Email:
    return Email(f"it.{uuid4().hex[:12]}@clinilink.test")


async def test_imported_test_users_have_exactly_their_one_role(
    provider: KeycloakAdminIdentityProvider,
) -> None:
    doctor = await provider.find_user_by_email(Email("doctor@clinilink.test"))
    assert doctor is not None
    assert doctor.user_id == UUID("00000000-0000-4000-8000-000000000002")
    assert doctor.enabled is True
    assert await provider.get_roles(doctor.user_id) == frozenset({RoleName.DOCTOR})


async def test_new_users_get_the_default_role_until_the_adapter_replaces_it(
    provider: KeycloakAdminIdentityProvider,
) -> None:
    user_id = await provider.create_user(email=unique_email(), full_name=FullName("It", "Test"))
    try:
        created = await provider.get_user(user_id)
        assert created is not None
        assert created.enabled is False
        # Keycloak always applies default-roles-clinilink, hence PATIENT:
        assert await provider.get_roles(user_id) == frozenset({RoleName.PATIENT})

        await provider.set_single_role(user_id, RoleName.DOCTOR)
        assert await provider.get_roles(user_id) == frozenset({RoleName.DOCTOR})
        await provider.set_single_role(user_id, RoleName.DOCTOR)  # idempotent
        assert await provider.get_roles(user_id) == frozenset({RoleName.DOCTOR})

        await provider.set_enabled(user_id, True)
        enabled = await provider.get_user(user_id)
        assert enabled is not None
        assert enabled.enabled is True
        await provider.set_enabled(user_id, True)  # idempotent

        await provider.logout_all_sessions(user_id)  # no session: still 204
    finally:
        await provider.delete_user(user_id)
    assert await provider.get_user(user_id) is None
    await provider.delete_user(user_id)  # deleting twice is fine


async def test_find_user_by_email_uses_exact_matching(
    provider: KeycloakAdminIdentityProvider,
) -> None:
    email = unique_email()
    user_id = await provider.create_user(email=email, full_name=FullName("It", "Test"))
    try:
        found = await provider.find_user_by_email(email)
        assert found is not None
        assert found.user_id == user_id
        assert await provider.find_user_by_email(Email(f"x{email.value}")) is None
    finally:
        await provider.delete_user(user_id)


async def test_duplicate_email_is_reported(provider: KeycloakAdminIdentityProvider) -> None:
    email = unique_email()
    user_id = await provider.create_user(email=email, full_name=FullName("It", "Test"))
    try:
        with pytest.raises(EmailAlreadyRegisteredError):
            await provider.create_user(email=email, full_name=FullName("It", "Test"))
    finally:
        await provider.delete_user(user_id)


async def test_unknown_user(provider: KeycloakAdminIdentityProvider) -> None:
    unknown = uuid4()
    assert await provider.get_user(unknown) is None
    with pytest.raises(UserNotFoundError):
        await provider.set_enabled(unknown, True)
    with pytest.raises(UserNotFoundError):
        await provider.get_roles(unknown)


async def test_wrong_client_secret_is_reported_as_unavailable(keycloak_url: str) -> None:
    config = KeycloakAdminConfig(
        base_url=keycloak_url,
        realm="clinilink",
        client_id="user-auth-service-admin",
        client_secret="not-the-secret",
    )
    async with httpx.AsyncClient() as client:
        provider = KeycloakAdminIdentityProvider(config, client)
        with pytest.raises(IdentityProviderUnavailableError):
            await provider.get_user(uuid4())
