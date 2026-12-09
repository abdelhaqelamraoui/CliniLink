from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.infrastructure.security.jwt_verifier import JWTVerifier
from app.presentation.dependencies.authentication import (
    get_current_user,
    get_jwt_verifier,
)
from app.presentation.security.authenticated_user import (
    AuthenticatedUser,
)


TEST_SECRET = "test-secret-for-unit-tests-only"
TEST_ISSUER = "https://identity.example.test/realms/clinilink"
TEST_AUDIENCE = "appointment-service"


class FakeJwksClient:
    def get_signing_key_from_jwt(self, token):
        class SigningKey:
            key = TEST_SECRET

        return SigningKey()


def create_token():
    now = datetime.now(timezone.utc)

    return jwt.encode(
        {
            "sub": "test-user",
            "iss": TEST_ISSUER,
            "aud": TEST_AUDIENCE,
            "iat": now,
            "exp": now + timedelta(minutes=5),
        },
        TEST_SECRET,
        algorithm="HS256",
    )


def create_test_client():
    test_app = FastAPI()

    @test_app.get("/protected")
    def protected_endpoint(
        user: AuthenticatedUser = Depends(get_current_user),
    ):
        return {
            "subject": user.subject,
        }

    verifier = JWTVerifier(
        issuer=TEST_ISSUER,
        audience=TEST_AUDIENCE,
        jwks_url="https://identity.example.test/certs",
        algorithms=("HS256",),
        jwks_client=FakeJwksClient(),
    )

    test_app.dependency_overrides[get_jwt_verifier] = (
        lambda: verifier
    )

    return TestClient(test_app)


def test_missing_bearer_token_returns_401():
    client = create_test_client()

    response = client.get("/protected")

    assert response.status_code == 401
    assert response.json()["detail"] == (
        "Authentication credentials are required."
    )


def test_valid_bearer_token_returns_authenticated_user():
    client = create_test_client()

    response = client.get(
        "/protected",
        headers={
            "Authorization": f"Bearer {create_token()}",
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "subject": "test-user",
    }


def test_invalid_bearer_token_returns_401():
    client = create_test_client()

    response = client.get(
        "/protected",
        headers={
            "Authorization": "Bearer invalid-token",
        },
    )

    assert response.status_code == 401