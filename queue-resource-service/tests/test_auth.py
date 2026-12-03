"""Token checks: dev mode (unsigned), Keycloak mode (JWKS / RS256) and role mapping."""
import time
import uuid

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

import app.auth as auth
from app.auth import principal_from_claims
from app.config import settings
from app.errors import ProblemError
from app.models import QueueType
from tests.conftest import DAY


def url():
    return f"/api/v1/queues/doctors/{uuid.uuid4()}?date={DAY}"


# ---------- claims -> principal ----------

def test_roles_come_from_realm_access_and_top_level_claim_and_are_upper_cased():
    p = principal_from_claims({"sub": str(uuid.uuid4()), "realm_access": {"roles": ["doctor"]}, "roles": ["Staff"]})
    assert p.roles == {"DOCTOR", "STAFF"} and p.is_staff


@pytest.mark.parametrize("claims", [{}, {"sub": "not-a-uuid"}])
def test_subject_must_be_a_uuid(claims):
    with pytest.raises(ProblemError) as exc:
        principal_from_claims(claims)
    assert exc.value.status == 401


def test_who_can_manage_which_queue():
    me, other = uuid.uuid4(), uuid.uuid4()
    doctor = principal_from_claims({"sub": str(me), "roles": ["DOCTOR"]})
    assert doctor.can_manage(QueueType.DOCTOR, me)
    assert not doctor.can_manage(QueueType.DOCTOR, other)
    assert not doctor.can_manage(QueueType.RESOURCE, me)
    # same id but without the DOCTOR role
    assert not principal_from_claims({"sub": str(me), "roles": ["PATIENT"]}).can_manage(QueueType.DOCTOR, me)
    for role in ("STAFF", "ADMIN", "SUPER_ADMIN"):
        p = principal_from_claims({"sub": str(other), "roles": [role]})
        assert p.can_manage(QueueType.DOCTOR, me) and p.can_manage(QueueType.RESOURCE, me)


# ---------- HTTP ----------

async def test_garbage_token_is_rejected(client):
    r = await client.get(url(), headers={"Authorization": "Bearer not.a.jwt"})
    assert r.status_code == 401 and r.json()["code"] == "UNAUTHORIZED"


async def test_non_bearer_scheme_is_rejected(client):
    r = await client.get(url(), headers={"Authorization": "Basic dXNlcjpwYXNz"})
    assert r.status_code == 401


async def test_no_auth_configured_returns_503(client, monkeypatch):
    monkeypatch.setattr(settings, "auth_allow_unverified", False)
    t = jwt.encode({"sub": str(uuid.uuid4())}, "x", algorithm="HS256")
    r = await client.get(url(), headers={"Authorization": f"Bearer {t}"})
    assert r.status_code == 503 and r.json()["code"] == "AUTH_NOT_CONFIGURED"


class FakeJwks:
    """Stands in for PyJWKClient (which would download Keycloak's keys)."""

    def __init__(self, public_key):
        self._key = public_key

    def get_signing_key_from_jwt(self, _token):
        return type("SigningKey", (), {"key": self._key})()


@pytest.fixture
def keycloak(monkeypatch):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(auth, "_jwks_client", FakeJwks(key.public_key()))
    monkeypatch.setattr(settings, "auth_allow_unverified", False)
    monkeypatch.setattr(settings, "auth_issuer", "http://keycloak/realms/clinilink")
    monkeypatch.setattr(settings, "auth_audience", "clinilink-api")
    return key


def signed(key, **overrides):
    claims = {"sub": str(uuid.uuid4()), "realm_access": {"roles": ["PATIENT"]},
              "iss": "http://keycloak/realms/clinilink", "aud": "clinilink-api", "exp": int(time.time()) + 60}
    claims.update(overrides)
    return {"Authorization": f"Bearer {jwt.encode(claims, key, algorithm='RS256')}"}


async def test_keycloak_signed_token_is_accepted(client, keycloak):
    assert (await client.get(url(), headers=signed(keycloak))).status_code == 200


@pytest.mark.parametrize("bad", [
    {"exp": int(time.time()) - 10},
    {"aud": "another-api"},
    {"iss": "http://evil/realms/clinilink"},
])
async def test_keycloak_rejects_expired_or_foreign_tokens(client, keycloak, bad):
    r = await client.get(url(), headers=signed(keycloak, **bad))
    assert r.status_code == 401 and r.json()["code"] == "UNAUTHORIZED"


async def test_keycloak_rejects_token_signed_with_another_key(client, keycloak):
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    assert (await client.get(url(), headers=signed(other))).status_code == 401


async def test_keycloak_mode_does_not_accept_unsigned_tokens(client, keycloak):
    t = jwt.encode({"sub": str(uuid.uuid4())}, "shared-secret", algorithm="HS256")
    assert (await client.get(url(), headers={"Authorization": f"Bearer {t}"})).status_code == 401
