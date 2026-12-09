"""Token validation with a real RSA key and a stubbed JWKS client."""

import time
import uuid

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app import auth
from app.config import get_settings

ISSUER = "http://localhost:8080/realms/clinilink"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
USER = uuid.uuid4()


class StubJwks:
    def get_signing_key_from_jwt(self, token):
        return type("K", (), {"key": KEY.public_key()})()


@pytest.fixture(autouse=True)
def configured(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "auth_jwks_url", "http://keycloak/certs")
    monkeypatch.setattr(s, "auth_issuer", ISSUER)
    monkeypatch.setattr(auth, "_jwks", StubJwks())


def token(key=KEY, **overrides) -> HTTPAuthorizationCredentials:
    claims = {"sub": str(USER), "iss": ISSUER, "aud": "clinilink-api", "exp": int(time.time()) + 60,
              "realm_access": {"roles": ["DOCTOR", "default-roles-clinilink"]}, **overrides}
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=jwt.encode(claims, key, algorithm="RS256"))


@pytest.mark.asyncio
async def test_a_valid_token_gives_the_user_and_roles():
    p = await auth.current_principal(token())
    assert p.user_id == USER and "DOCTOR" in p.roles and not p.is_staff


@pytest.mark.asyncio
@pytest.mark.parametrize("bad", [
    {"key": OTHER_KEY},
    {"aud": "another-api"},
    {"iss": "http://evil/realms/clinilink"},
    {"exp": int(time.time()) - 120},
    {"sub": "not-a-uuid"},
])
async def test_invalid_tokens_are_refused(bad):
    with pytest.raises(HTTPException) as e:
        await auth.current_principal(token(**bad))
    assert e.value.status_code == 401


@pytest.mark.asyncio
async def test_no_token_is_refused():
    with pytest.raises(HTTPException) as e:
        await auth.current_principal(None)
    assert e.value.status_code == 401
