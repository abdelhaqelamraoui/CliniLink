from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import jwt
import pytest

from app.infrastructure.security.jwt_verifier import (
    InvalidAccessTokenError,
    JWTVerifier,
)


TEST_SECRET = "test-secret-for-unit-tests-only"
TEST_ISSUER = "https://identity.example.test/realms/clinilink"
TEST_AUDIENCE = "appointment-service"


class FakeJwksClient:
    def get_signing_key_from_jwt(self, token):
        return SimpleNamespace(key=TEST_SECRET)


@pytest.fixture
def verifier():
    return JWTVerifier(
        issuer=TEST_ISSUER,
        audience=TEST_AUDIENCE,
        jwks_url="https://identity.example.test/certs",
        algorithms=("HS256",),
        jwks_client=FakeJwksClient(),
    )


def create_token(
    *,
    issuer=TEST_ISSUER,
    audience=TEST_AUDIENCE,
    subject="test-user",
    expiration=None,
    include_issued_at=True,
    secret=TEST_SECRET,
):
    now = datetime.now(timezone.utc)

    payload = {
        "sub": subject,
        "iss": issuer,
        "aud": audience,
        "exp": expiration or now + timedelta(minutes=5),
    }

    if include_issued_at:
        payload["iat"] = now

    return jwt.encode(
        payload,
        secret,
        algorithm="HS256",
    )


def test_verifies_valid_token(verifier):
    token = create_token()

    claims = verifier.verify(token)

    assert claims["sub"] == "test-user"
    assert claims["iss"] == TEST_ISSUER
    assert claims["aud"] == TEST_AUDIENCE


def test_rejects_invalid_signature(verifier):
    token = create_token(secret="different-test-secret")

    with pytest.raises(InvalidAccessTokenError):
        verifier.verify(token)


def test_rejects_expired_token(verifier):
    token = create_token(
        expiration=datetime.now(timezone.utc) - timedelta(minutes=5)
    )

    with pytest.raises(InvalidAccessTokenError):
        verifier.verify(token)


def test_rejects_wrong_issuer(verifier):
    token = create_token(
        issuer="https://wrong-issuer.example.test"
    )

    with pytest.raises(InvalidAccessTokenError):
        verifier.verify(token)


def test_rejects_wrong_audience(verifier):
    token = create_token(
        audience="another-service"
    )

    with pytest.raises(InvalidAccessTokenError):
        verifier.verify(token)


def test_rejects_missing_subject(verifier):
    now = datetime.now(timezone.utc)

    token = jwt.encode(
        {
            "iss": TEST_ISSUER,
            "aud": TEST_AUDIENCE,
            "exp": now + timedelta(minutes=5),
            "iat": now,
        },
        TEST_SECRET,
        algorithm="HS256",
    )

    with pytest.raises(InvalidAccessTokenError):
        verifier.verify(token)


def test_rejects_missing_issued_at(verifier):
    token = create_token(include_issued_at=False)

    with pytest.raises(InvalidAccessTokenError):
        verifier.verify(token)


def test_rejects_empty_subject(verifier):
    token = create_token(subject="   ")

    with pytest.raises(InvalidAccessTokenError):
        verifier.verify(token)