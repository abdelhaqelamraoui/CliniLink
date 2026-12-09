import os
from uuid import UUID

from fastapi import HTTPException, status

from app.domain.entities.appointment import Appointment
from app.presentation.security.authenticated_user import AuthenticatedUser


def _get_profile_id(
    user: AuthenticatedUser,
    claim_setting: str,
    default_claim: str,
    profile_name: str,
) -> UUID:
    """Read a trusted profile UUID from the verified JWT claims."""

    claim_name = os.getenv(claim_setting, default_claim)
    raw_value = user.claims.get(claim_name)

    if not isinstance(raw_value, str):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Authenticated user has no {profile_name} profile.",
        )

    try:
        return UUID(raw_value)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Authenticated user's {profile_name} profile is invalid.",
        ) from exc


def get_authenticated_patient_id(user: AuthenticatedUser) -> UUID:
    return _get_profile_id(
        user,
        "JWT_PATIENT_ID_CLAIM",
        "patient_id",
        "patient",
    )


def get_authenticated_doctor_id(user: AuthenticatedUser) -> UUID:
    return _get_profile_id(
        user,
        "JWT_DOCTOR_ID_CLAIM",
        "doctor_id",
        "doctor",
    )


def require_patient_ownership(
    appointment: Appointment,
    patient_id: UUID,
) -> None:
    if appointment.patient_id != patient_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access this appointment.",
        )


def require_doctor_ownership(
    appointment: Appointment,
    doctor_id: UUID,
) -> None:
    if appointment.doctor_id != doctor_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access this appointment.",
        )


def require_appointment_read_access(
    appointment: Appointment,
    user: AuthenticatedUser,
) -> None:
    """Allow the appointment's patient or doctor to read it."""

    try:
        patient_id = get_authenticated_patient_id(user)
        if appointment.patient_id == patient_id:
            return
    except HTTPException:
        pass

    try:
        doctor_id = get_authenticated_doctor_id(user)
        if appointment.doctor_id == doctor_id:
            return
    except HTTPException:
        pass

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You are not authorized to access this appointment.",
    )