"""A real Keycloak 26.8.2 in a throw-away container, with the clinilink realm.

The realm is created by POSTing infra/keycloak/clinilink-realm.json to the Admin API
(the two ${...} placeholders replaced by throw-away TEST values), because bind-mounting a path
from inside the test container is not possible with a host Docker daemon.
"""

from __future__ import annotations

import os
import time
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import httpx
import pytest
import pytest_asyncio

from src.infrastructure.identity.keycloak_admin import (
    KeycloakAdminConfig,
    KeycloakAdminIdentityProvider,
)

KEYCLOAK_IMAGE = "quay.io/keycloak/keycloak:26.8.2"
REALM_FILE = Path(
    os.environ.get("KEYCLOAK_REALM_FILE", "/workspace/infra/keycloak/clinilink-realm.json")
)
MASTER_ADMIN = ("admin", "test-only-master-admin")  # throw-away container
TEST_CLIENT_SECRET = "test-only-admin-client-secret"
TEST_USER_PASSWORD = "TestOnly-Passw0rd-123!"


def _wait_until_ready(url: str, timeout_seconds: float = 240.0) -> None:
    deadline = time.monotonic() + timeout_seconds
    while True:
        try:
            if httpx.get(f"{url}/realms/master", timeout=5).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        if time.monotonic() > deadline:
            raise TimeoutError("Keycloak did not become ready in time")
        time.sleep(2)


def _create_realm(url: str) -> None:
    token = (
        httpx.post(
            f"{url}/realms/master/protocol/openid-connect/token",
            data={
                "grant_type": "password",
                "client_id": "admin-cli",
                "username": MASTER_ADMIN[0],
                "password": MASTER_ADMIN[1],
            },
            timeout=15,
        )
        .raise_for_status()
        .json()["access_token"]
    )
    content = (
        REALM_FILE.read_text(encoding="utf-8")
        .replace("${MS1_KC_ADMIN_CLIENT_SECRET}", TEST_CLIENT_SECRET)
        .replace("${KEYCLOAK_DEV_USER_PASSWORD}", TEST_USER_PASSWORD)
    )
    response = httpx.post(
        f"{url}/admin/realms",
        content=content,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        timeout=60,
    )
    response.raise_for_status()


@pytest.fixture(scope="session")
def keycloak_url() -> Iterator[str]:
    if not REALM_FILE.exists():
        pytest.skip(f"realm file not found at {REALM_FILE} (mount infra/keycloak, see phase 3e)")

    from testcontainers.core.container import DockerContainer

    container = (
        DockerContainer(KEYCLOAK_IMAGE)
        .with_env("KC_BOOTSTRAP_ADMIN_USERNAME", MASTER_ADMIN[0])
        .with_env("KC_BOOTSTRAP_ADMIN_PASSWORD", MASTER_ADMIN[1])
        .with_env("KC_HTTP_ENABLED", "true")
        .with_command("start-dev")
        .with_exposed_ports(8080)
    )
    with container:
        url = f"http://{container.get_container_host_ip()}:{container.get_exposed_port(8080)}"
        _wait_until_ready(url)
        _create_realm(url)
        yield url


@pytest_asyncio.fixture
async def provider(keycloak_url: str) -> AsyncIterator[KeycloakAdminIdentityProvider]:
    config = KeycloakAdminConfig(
        base_url=keycloak_url,
        realm="clinilink",
        client_id="user-auth-service-admin",
        client_secret=TEST_CLIENT_SECRET,
    )
    async with httpx.AsyncClient() as client:
        yield KeycloakAdminIdentityProvider(config, client)
