from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any
from uuid import UUID

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from src.domain.errors import IdentityProviderUnavailableError, UnauthenticatedError
from src.domain.value_objects import RoleName
from src.infrastructure.security.jwks import JwksCache
from src.infrastructure.security.jwt_validator import JwtTokenValidator

KID = "sig-key-1"
ISSUER = "http://localhost:8080/realms/clinilink"
AUDIENCE = "clinilink-api"
USER_ID = "00000000-0000-4000-8000-000000000001"
KEY_A = rsa.generate_private_key(public_exponent=65537, key_size=2048)
KEY_B = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def jwk(key: rsa.RSAPrivateKey, kid: str, *, alg: str = "RS256", use: str = "sig") -> dict[str, Any]:
    entry: dict[str, Any] = json.loads(RSAAlgorithm.to_jwk(key.public_key()))
    entry.update(kid=kid, alg=alg, use=use)
    return entry


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class FakeJwksServer:
    def __init__(self) -> None:
        self.keys: dict[str, rsa.RSAPrivateKey] = {KID: KEY_A}
        self.requests = 0
        self.fail = False

    def handle(self, _: httpx.Request) -> httpx.Response:
        self.requests += 1
        if self.fail:
            return httpx.Response(503)
        entries = [jwk(key, kid) for kid, key in self.keys.items()]
        entries.append(jwk(KEY_B, "enc-key-1", alg="RSA-OAEP", use="enc"))
        return httpx.Response(200, json={"keys": entries})


def make(
    server: FakeJwksServer, clock: FakeClock | None = None, *, leeway: int = 10
) -> tuple[JwtTokenValidator, FakeClock]:
    clock = clock or FakeClock()
    cache = JwksCache(
        "http://keycloak.test/certs",
        httpx.AsyncClient(transport=httpx.MockTransport(server.handle)),
        ttl_seconds=600,
        min_refresh_interval_seconds=30,
        timeout=2.0,
        clock=clock,
    )
    return JwtTokenValidator(cache, issuer=ISSUER, audience=AUDIENCE, leeway_seconds=leeway), clock


def claims(**overrides: Any) -> dict[str, Any]:
    now = int(time.time())
    base: dict[str, Any] = {
        "iss": ISSUER,
        "aud": [AUDIENCE],
        "sub": USER_ID,
        "iat": now,
        "exp": now + 300,
        "email": "Pauline@Clinilink.test",
        "email_verified": True,
        "given_name": "Pauline",
        "family_name": "Martin",
        "realm_access": {"roles": ["PATIENT", "offline_access", "default-roles-clinilink"]},
    }
    base.update(overrides)
    return {name: value for name, value in base.items() if value is not None}


def token(
    payload: dict[str, Any] | None = None,
    *,
    key: rsa.RSAPrivateKey = KEY_A,
    kid: str | None = KID,
) -> str:
    headers = {"kid": kid} if kid else {}
    return jwt.encode(payload or claims(), key, algorithm="RS256", headers=headers)


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


#   happy path


async def test_valid_token_yields_a_principal() -> None:
    validator, _ = make(FakeJwksServer())
    principal = await validator.validate(token())
    assert principal.user_id == UUID(USER_ID)
    assert principal.email == "pauline@clinilink.test"
    assert principal.email_verified is True
    assert (principal.first_name, principal.last_name) == ("Pauline", "Martin")
    assert principal.roles == frozenset({RoleName.PATIENT})  # other realm roles are dropped


async def test_audience_may_be_a_plain_string() -> None:
    validator, _ = make(FakeJwksServer())
    assert await validator.validate(token(claims(aud=AUDIENCE)))


async def test_audience_list_may_contain_other_audiences() -> None:
    validator, _ = make(FakeJwksServer())
    assert await validator.validate(token(claims(aud=["account", AUDIENCE])))


async def test_token_without_realm_access_has_no_roles() -> None:
    validator, _ = make(FakeJwksServer())
    principal = await validator.validate(token(claims(realm_access=None)))
    assert principal.roles == frozenset()


async def test_unverified_email_flag_is_preserved() -> None:
    validator, _ = make(FakeJwksServer())
    principal = await validator.validate(token(claims(email_verified=False)))
    assert principal.email_verified is False


#   rejections


async def test_expired_token_is_rejected_but_leeway_is_honoured() -> None:
    validator, _ = make(FakeJwksServer(), leeway=10)
    now = int(time.time())
    assert await validator.validate(token(claims(exp=now - 5)))
    with pytest.raises(UnauthenticatedError):
        await validator.validate(token(claims(exp=now - 60)))


async def test_wrong_audience_is_rejected() -> None:
    validator, _ = make(FakeJwksServer())
    with pytest.raises(UnauthenticatedError):
        await validator.validate(token(claims(aud=["clinilink-other"])))


async def test_wrong_issuer_is_rejected() -> None:
    validator, _ = make(FakeJwksServer())
    with pytest.raises(UnauthenticatedError):
        await validator.validate(
            token(claims(iss="http://keycloak:8080/realms/clinilink"))
        )


@pytest.mark.parametrize("missing", ["exp", "iss", "sub", "aud"])
async def test_required_claims_are_enforced(missing: str) -> None:
    validator, _ = make(FakeJwksServer())
    with pytest.raises(UnauthenticatedError):
        await validator.validate(token({k: v for k, v in claims().items() if k != missing}))


async def test_subject_must_be_a_uuid() -> None:
    validator, _ = make(FakeJwksServer())
    with pytest.raises(UnauthenticatedError):
        await validator.validate(token(claims(sub="not-a-uuid")))


async def test_token_signed_by_another_key_is_rejected() -> None:
    validator, _ = make(FakeJwksServer())
    with pytest.raises(UnauthenticatedError):
        await validator.validate(token(key=KEY_B))


async def test_tampered_payload_is_rejected() -> None:
    validator, _ = make(FakeJwksServer())
    header, _, signature = token().split(".")
    forged_payload = b64(json.dumps(claims(realm_access={"roles": ["SUPER_ADMIN"]})).encode())
    with pytest.raises(UnauthenticatedError):
        await validator.validate(f"{header}.{forged_payload}.{signature}")


async def test_alg_none_is_rejected() -> None:
    validator, _ = make(FakeJwksServer())
    unsigned = jwt.encode(claims(), None, algorithm="none", headers={"kid": KID})
    with pytest.raises(UnauthenticatedError):
        await validator.validate(unsigned)


async def test_hs256_forgery_is_rejected() -> None:
    validator, _ = make(FakeJwksServer())
    header = b64(json.dumps({"alg": "HS256", "typ": "JWT", "kid": KID}).encode())
    payload = b64(json.dumps(claims()).encode())
    signature = hmac.new(b"anything", f"{header}.{payload}".encode(), hashlib.sha256).digest()
    with pytest.raises(UnauthenticatedError):
        await validator.validate(f"{header}.{payload}.{b64(signature)}")


async def test_token_without_kid_is_rejected() -> None:
    validator, _ = make(FakeJwksServer())
    with pytest.raises(UnauthenticatedError):
        await validator.validate(token(kid=None))


async def test_encryption_key_cannot_verify_signatures() -> None:
    validator, _ = make(FakeJwksServer())
    with pytest.raises(UnauthenticatedError):
        await validator.validate(token(key=KEY_B, kid="enc-key-1"))


@pytest.mark.parametrize("garbage", ["", "abc", "a.b.c", "....", "Bearer x", "é.é.é"])
async def test_garbage_is_rejected(garbage: str) -> None:
    validator, _ = make(FakeJwksServer())
    with pytest.raises(UnauthenticatedError):
        await validator.validate(garbage)


#  --- caching


async def test_keys_are_fetched_once_and_cached() -> None:
    server = FakeJwksServer()
    validator, _ = make(server)
    for _ in range(5):
        await validator.validate(token())
    assert server.requests == 1


async def test_unknown_kid_refreshes_at_most_once_per_interval() -> None:
    server = FakeJwksServer()
    validator, clock = make(server)
    for _ in range(3):
        with pytest.raises(UnauthenticatedError):
            await validator.validate(token(kid="ghost"))
    assert server.requests == 1

    clock.advance(31)
    with pytest.raises(UnauthenticatedError):
        await validator.validate(token(kid="ghost"))
    assert server.requests == 2


async def test_key_rotation_is_picked_up() -> None:
    server = FakeJwksServer()
    validator, clock = make(server)
    await validator.validate(token())

    server.keys["sig-key-2"] = KEY_B
    clock.advance(31)

    assert await validator.validate(token(key=KEY_B, kid="sig-key-2"))
    assert server.requests == 2


async def test_stale_keys_keep_working_when_the_provider_is_down() -> None:
    server = FakeJwksServer()
    validator, clock = make(server)
    await validator.validate(token())

    server.fail = True
    clock.advance(601)  # past the TTL

    assert await validator.validate(token())
    assert server.requests == 2  # a refresh was attempted and failed


async def test_no_cached_keys_and_provider_down_is_unavailable_without_hammering() -> None:
    server = FakeJwksServer()
    server.fail = True
    validator, _ = make(server)
    for _ in range(3):
        with pytest.raises(IdentityProviderUnavailableError):
            await validator.validate(token())
    assert server.requests == 1