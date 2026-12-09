from uuid import UUID

from app.presentation.security.authenticated_user import AuthenticatedUser


TEST_PATIENT_ID = UUID("11111111-1111-4111-8111-111111111111")
TEST_DOCTOR_ID = UUID("22222222-2222-4222-8222-222222222222")


def get_test_authenticated_user() -> AuthenticatedUser:
    """Return a test identity with patient and doctor profile claims."""

    return AuthenticatedUser(
        subject="test-keycloak-subject",
        claims={
            "sub": "test-keycloak-subject",
            "patient_id": str(TEST_PATIENT_ID),
            "doctor_id": str(TEST_DOCTOR_ID),
        },
    )