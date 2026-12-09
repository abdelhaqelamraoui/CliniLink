"""Self-service profile endpoints. Identity comes from the access token only."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, Response

from src.application import profile as profile_use_cases
from src.application.auth import Principal
from src.application.identity import IdentityProvider
from src.interfaces.api.dependencies import (
    Container,
    get_container,
    get_correlation_id,
    get_identity,
    get_principal,
)
from src.interfaces.api.schemas import (
    ProblemDetails,
    ProvisionProfileRequest,
    UpdateProfileRequest,
    UserProfileResponse,
)

_PROBLEM: dict[str, Any] = {"model": ProblemDetails, "media_type": "application/problem+json"}

router = APIRouter(
    prefix="/api/v1/users",
    tags=["users"],
    responses={
        401: {**_PROBLEM, "description": "Missing, invalid or expired access token"},
        503: {**_PROBLEM, "description": "Identity provider unavailable (signing keys)"},
    },
)

PrincipalDep = Annotated[Principal, Depends(get_principal)]
ContainerDep = Annotated[Container, Depends(get_container)]
CorrelationDep = Annotated[str, Depends(get_correlation_id)]
IdentityDep = Annotated[IdentityProvider, Depends(get_identity)]


@router.post(
    "/me",
    status_code=201,
    response_model=UserProfileResponse,
    summary="Provision my profile (idempotent just-in-time)",
    description=(
        "Call this right after a user's FIRST login. Creates the MS1 profile from the token "
        "claims (email, given_name, family_name). Only a self-registered PATIENT with a verified "
        "email may do this. Repeating the call returns the existing profile (200)."
    ),
    responses={
        200: {"model": UserProfileResponse, "description": "The profile already existed"},
        400: {**_PROBLEM, "description": "Validation failed"},
        403: {**_PROBLEM, "description": "Not allowed to self-provision, or account deactivated"},
        409: {**_PROBLEM, "description": "The email belongs to another account"},
    },
)
async def provision_my_profile(
    response: Response,
    principal: PrincipalDep,
    container: ContainerDep,
    correlation_id: CorrelationDep,
    body: Annotated[ProvisionProfileRequest | None, Body()] = None,
) -> UserProfileResponse:
    result = await profile_use_cases.provision_own_profile(
        container.uow_factory,
        principal,
        now=container.clock(),
        correlation_id=correlation_id,
        phone=body.phone if body else None,
        date_of_birth=body.date_of_birth if body else None,
    )
    if not result.created:
        response.status_code = 200
    return UserProfileResponse.from_account(result.account)


@router.get(
    "/me",
    response_model=UserProfileResponse,
    summary="Read my profile",
    responses={
        403: {**_PROBLEM, "description": "Account deactivated"},
        404: {**_PROBLEM, "description": "No profile yet: call POST /api/v1/users/me"},
    },
)
async def read_my_profile(principal: PrincipalDep, container: ContainerDep) -> UserProfileResponse:
    account = await profile_use_cases.get_own_profile(container.uow_factory, principal)
    return UserProfileResponse.from_account(account)


@router.put(
    "/me",
    response_model=UserProfileResponse,
    summary="Update my profile (the email cannot be changed)",
    responses={
        400: {**_PROBLEM, "description": "Validation failed (including an `email` field)"},
        403: {**_PROBLEM, "description": "Account deactivated"},
        404: {**_PROBLEM, "description": "No profile yet: call POST /api/v1/users/me"},
        409: {**_PROBLEM, "description": "Stale `version`"},
        503: {
            **_PROBLEM,
            "description": "The name could not be changed in Keycloak; nothing saved",
        },
    },
)
async def update_my_profile(
    body: UpdateProfileRequest,
    principal: PrincipalDep,
    identity: IdentityDep,
    container: ContainerDep,
    correlation_id: CorrelationDep,
) -> UserProfileResponse:
    account = await profile_use_cases.update_own_profile(
        container.uow_factory,
        identity,
        principal,
        first_name=body.first_name,
        last_name=body.last_name,
        phone=body.phone,
        date_of_birth=body.date_of_birth,
        expected_version=body.version,
        now=container.clock(),
        correlation_id=correlation_id,
    )
    return UserProfileResponse.from_account(account)
