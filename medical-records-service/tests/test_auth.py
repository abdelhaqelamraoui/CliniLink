"""Access tokens checked with a real RSA signature and key set, without Keycloak."""

import base64
import json
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.testclient import TestClient

from app import auth
from app.config import Settings
from app.main import app
from tests.conftest import DOCTOR

ISSUER = "http://keycloak.test/realms/clinilink"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
ME = "/api/v1/reports/me"


def jwks() -> dict:
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(KEY.public_key()))
    return {"keys": [{**jwk, "kid": "k1", "use": "sig", "alg": "RS256"}]}


def token(key=KEY, algorithm="RS256", drop: str | None = None, **claims) -> str:
    now = int(time.time())
    payload = {
        "sub": str(DOCTOR),
        "iss": ISSUER,
        "aud": ["account", "clinilink-api"],
        "iat": now,
        "exp": now + 300,
        "realm_access": {"roles": ["doctor"]},
        **claims,
    }
    payload.pop(drop, None)
    return jwt.encode(payload, key, algorithm=algorithm, headers={"kid": "k1"})


@pytest.fixture(autouse=True)
def keycloak(monkeypatch):
    settings = Settings(auth_jwks_url="http://keycloak.test/certs", auth_issuer=ISSUER)
    monkeypatch.setattr(auth, "get_settings", lambda: settings)
    monkeypatch.setattr(auth, "_jwks", None)
    monkeypatch.setattr(jwt.PyJWKClient, "fetch_data", lambda self: jwks())


def viewer(raw: str):
    return auth.current_viewer(HTTPAuthorizationCredentials(scheme="Bearer", credentials=raw))


def test_a_valid_token_gives_the_user_id_and_roles():
    v = viewer(token())
    assert v.user_id == DOCTOR
    assert v.is_doctor and not v.is_patient


def test_a_token_without_roles_has_none():
    assert viewer(token(drop="realm_access")).roles == frozenset()


def alg_none() -> str:
    def part(value: dict) -> str:
        return base64.urlsafe_b64encode(json.dumps(value).encode()).rstrip(b"=").decode()

    claims = jwt.decode(token(), options={"verify_signature": False})
    return f"{part({'alg': 'none', 'kid': 'k1'})}.{part(claims)}."


@pytest.mark.parametrize(
    "raw",
    [
        pytest.param(lambda: token(exp=int(time.time()) - 60), id="expired"),
        pytest.param(lambda: token(aud="another-api"), id="wrong audience"),
        pytest.param(lambda: token(iss="http://evil.test/realms/x"), id="wrong issuer"),
        pytest.param(lambda: token(key=OTHER_KEY), id="signed with another key"),
        pytest.param(lambda: token(key="s" * 32, algorithm="HS256"), id="wrong algorithm"),
        pytest.param(alg_none, id="unsigned"),
        pytest.param(lambda: token(drop="exp"), id="no expiry"),
        pytest.param(lambda: token(drop="aud"), id="no audience"),
        pytest.param(lambda: token(drop="sub"), id="no subject"),
        pytest.param(lambda: token(sub="not-a-uuid"), id="subject is not a user id"),
        pytest.param(lambda: "not.a.token", id="malformed"),
    ],
)
def test_a_bad_token_is_refused(raw):
    # No database needed: the token is refused before the route runs.
    r = TestClient(app).get(ME, headers={"Authorization": f"Bearer {raw()}"})
    assert r.status_code == 401
    assert r.json()["code"] == "UNAUTHENTICATED"


def test_no_token_is_refused():
    assert TestClient(app).get(ME).status_code == 401


def test_unreachable_signing_keys_are_a_503(monkeypatch):
    def unreachable(self):
        raise jwt.PyJWKClientConnectionError("connection refused")

    monkeypatch.setattr(jwt.PyJWKClient, "fetch_data", unreachable)
    r = TestClient(app).get(ME, headers={"Authorization": f"Bearer {token()}"})
    assert r.status_code == 503 and r.json()["code"] == "SERVICE_UNAVAILABLE"
