"""Administrative user endpoints (permission codes come from shared/policy)."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Response

from src.application import admin_users as use_cases
from src.application.identity import IdentityProvider
from src.domain.value_objects import (
    AccountStatus,
    Actor,
    DateOfBirth,
    Email,
    FullName,
    PhoneNumber,
    RoleName,
)
from src.interfaces.api.admin_schemas import (
    CreatedUserResponse,
    CreateUserRequest,
    UserPageResponse,
)
from src.interfaces.api.dependencies import (
    Container,
    get_container,
    get_correlation_id,
    get_identity,
    require_permission,
)
from src.interfaces.api.schemas import ProblemDetails, UserProfileResponse

_PROBLEM: dict[str, Any] = {"model": ProblemDetails, "media_type": "application/problem+json"}
PATH = "/api/v1/admin/users"

router = APIRouter(
    prefix=PATH,
    tags=["admin: users"],
    responses={
        401: {**_PROBLEM, "description": "Missing, invalid or expired access token"},
        403: {**_PROBLEM, "description": "The caller is not allowed to do this"},
        503: {**_PROBLEM, "description": "Identity provider unavailable"},
    },
)

ContainerDep = Annotated[Container, Depends(get_container)]
CorrelationDep = Annotated[str, Depends(get_correlation_id)]


@router.get(
    "",
    response_model=UserPageResponse,
    dependencies=[Depends(require_permission("user:read:any"))],
    summary="Search user accounts",
    description="Needs permission `user:read:any` (ADMIN, SUPER_ADMIN).",
)
async def list_users(
    container: ContainerDep,
    q: Annotated[
        str | None,
        Query(max_length=100, description="Matches e-mail, first name or last name."),
    ] = None,
    role: RoleName | None = None,
    status: Annotated[AccountStatus | None, Query(alias="status")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> UserPageResponse:
    result = await use_cases.list_users(
        container.uow_factory, text=q, role=role, status=status, page=page, limit=limit
    )
    return UserPageResponse.from_page(result, page=page, limit=limit)


@router.get(
    "/{user_id}",
    response_model=UserProfileResponse,
    dependencies=[Depends(require_permission("user:read:any"))],
    summary="Read one user account",
    responses={404: {**_PROBLEM, "description": "No such account"}},
)
async def read_user(user_id: UUID, container: ContainerDep) -> UserProfileResponse:
    account = await use_cases.get_user(container.uow_factory, user_id)
    return UserProfileResponse.from_account(account)


@router.post(
    "",
    status_code=201,
    response_model=CreatedUserResponse,
    summary="Create an account for a doctor, staff member or administrator",
    description=(
        "Needs permission `user:create:privileged`. ADMIN may create DOCTOR and STAFF; "
        "SUPER_ADMIN may create any role. Creates the Keycloak user with exactly this one role, "
        "the MS1 account and a `UserAccountCreated` event, then e-mails a link to verify the "
        "address and set a password.\n\n"
        "**Idempotency-Key** (UUID) is required. Repeating the same request with the same key "
        "returns the original result with `Idempotent-Replayed: true`. After a failure "
        "(for example 503) retry with the SAME key."
    ),
    responses={
        400: {**_PROBLEM, "description": "Validation failed or Idempotency-Key missing/invalid"},
        403: {**_PROBLEM, "description": "Not allowed, or role not assignable by this caller"},
        409: {
            **_PROBLEM,
            "description": "E-mail already registered, or the same request is still running",
        },
        422: {**_PROBLEM, "description": "Idempotency-Key already used for a different request"},
    },
)
async def create_user(
    body: CreateUserRequest,
    response: Response,
    actor: Annotated[Actor, Depends(require_permission("user:create:privileged"))],
    container: ContainerDep,
    identity: Annotated[IdentityProvider, Depends(get_identity)],
    correlation_id: CorrelationDep,
    idempotency_key: Annotated[
        UUID,
        Header(alias="Idempotency-Key", description="A fresh UUID per logical request."),
    ],
) -> CreatedUserResponse:
    now = container.clock()
    created = await use_cases.create_account_idempotent(
        container.uow_factory,
        identity,
        actor=actor,
        key=idempotency_key,
        path=PATH,
        payload=body.model_dump(mode="json"),
        email=Email(body.email),
        full_name=FullName(body.first_name, body.last_name),
        role=body.role,
        phone=PhoneNumber(body.phone) if body.phone is not None else None,
        date_of_birth=_birth_date(body.date_of_birth, now.date()),
        now=now,
        correlation_id=correlation_id,
    )
    if created.replayed:
        response.headers["Idempotent-Replayed"] = "true"
    account = await use_cases.get_user(container.uow_factory, created.user_id)
    profile = UserProfileResponse.from_account(account)
    return CreatedUserResponse(**profile.model_dump(), setup_email_sent=created.setup_email_sent)


def _birth_date(value: date | None, today: date) -> DateOfBirth | None:
    return DateOfBirth.of(value, today=today) if value is not None else None
