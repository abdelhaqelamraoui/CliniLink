"""Doubles for the logout endpoint."""

from __future__ import annotations

import base64
import json
from uuid import UUID


class FakeSessionRevoker:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []
        self.failure: Exception | None = None

    async def revoke(self, *, client_id: str, refresh_token: str) -> None:
        self.calls.append((client_id, refresh_token))
        if self.failure is not None:
            raise self.failure


def _part(data: dict[str, object]) -> str:
    return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()


def make_refresh_token(sub: UUID | str, *, azp: str = "clinilink-web", typ: str = "Refresh") -> str:
    """An unsigned token shaped like a Keycloak refresh token (the fake revoker ignores it)."""
    return (
        f"{_part({'alg': 'HS512'})}.{_part({'sub': str(sub), 'azp': azp, 'typ': typ})}.sig-sig-sig"
    )
