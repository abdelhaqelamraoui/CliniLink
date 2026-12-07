"""Administrative user endpoints (permission codes come from shared/policy)."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Response

from src.application import admin_account_changes as changes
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
    ChangeRoleRequest,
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
IdentityDep = Annotated[IdentityProvider, Depends(get_identity)]
CorrelationDep = Annotated[str, Depends(get_correlation_id)]
IdempotencyKeyHeader = Annotated[
    UUID,
    Header(alias="Idempotency-Key", description="A fresh UUID per logical request."),
]
_IDEMPOTENCY_NOTE = (
    "**Idempotency-Key** (UUID) is required. Repeating the same request with the same key "
    "returns the original result with `Idempotent-Replayed: true`. After a failure "
    "(for example 503) retry with the SAME key."
)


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
        "address and set a password.\n\n" + _IDEMPOTENCY_NOTE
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
    identity: IdentityDep,
    correlation_id: CorrelationDep,
    idempotency_key: IdempotencyKeyHeader,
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


@router.put(
    "/{user_id}/roles",
    response_model=UserProfileResponse,
    summary="Replace the role of an account",
    description=(
        "Needs permission `role:assign`. ADMIN may assign DOCTOR and STAFF to PATIENT, DOCTOR or "
        "STAFF accounts; SUPER_ADMIN may assign any role to any account except their own. "
        "The Keycloak role is replaced too (exactly one role). Moving an account away from STAFF "
        "removes its staff assignments. Repeating the call re-applies the Keycloak side."
    ),
    responses={
        400: {**_PROBLEM, "description": "Validation failed"},
        404: {**_PROBLEM, "description": "No such account"},
        409: {
            **_PROBLEM,
            "description": "Stale `version`, or this would remove the last active SUPER_ADMIN",
        },
    },
)
async def change_role(
    user_id: UUID,
    body: ChangeRoleRequest,
    actor: Annotated[Actor, Depends(require_permission("role:assign"))],
    container: ContainerDep,
    identity: IdentityDep,
    correlation_id: CorrelationDep,
) -> UserProfileResponse:
    account = await changes.change_account_role(
        container.uow_factory,
        identity,
        actor=actor,
        target_id=user_id,
        new_role=body.role,
        expected_version=body.version,
        now=container.clock(),
        correlation_id=correlation_id,
    )
    return UserProfileResponse.from_account(account)


@router.post(
    "/{user_id}/deactivate",
    response_model=UserProfileResponse,
    summary="Deactivate an account",
    description=(
        "Needs permission `user:deactivate`. ADMIN may deactivate PATIENT, DOCTOR and STAFF "
        "accounts; SUPER_ADMIN any account except their own. Disables the Keycloak user AND "
        "revokes all its sessions; MS1 stops serving the account immediately. "
        "Repeating the call re-applies the Keycloak side.\n\n" + _IDEMPOTENCY_NOTE
    ),
    responses={
        400: {**_PROBLEM, "description": "Idempotency-Key missing or invalid"},
        404: {**_PROBLEM, "description": "No such account"},
        409: {
            **_PROBLEM,
            "description": "Same request still running, or this would remove the last SUPER_ADMIN",
        },
        422: {**_PROBLEM, "description": "Idempotency-Key already used for a different request"},
    },
)
async def deactivate_user(
    user_id: UUID,
    response: Response,
    actor: Annotated[Actor, Depends(require_permission("user:deactivate"))],
    container: ContainerDep,
    identity: IdentityDep,
    correlation_id: CorrelationDep,
    idempotency_key: IdempotencyKeyHeader,
) -> UserProfileResponse:
    result = await changes.deactivate_account(
        container.uow_factory,
        identity,
        actor=actor,
        target_id=user_id,
        key=idempotency_key,
        path=f"{PATH}/{user_id}/deactivate",
        now=container.clock(),
        correlation_id=correlation_id,
    )
    if result.replayed:
        response.headers["Idempotent-Replayed"] = "true"
    return UserProfileResponse.from_account(result.account)


@router.post(
    "/{user_id}/reactivate",
    response_model=UserProfileResponse,
    summary="Reactivate an account",
    description=(
        "Needs permission `user:deactivate`. Re-enables the Keycloak user and lets MS1 serve the "
        "account again. Repeating the call re-applies the Keycloak side.\n\n" + _IDEMPOTENCY_NOTE
    ),
    responses={
        400: {**_PROBLEM, "description": "Idempotency-Key missing or invalid"},
        404: {**_PROBLEM, "description": "No such account"},
        409: {**_PROBLEM, "description": "Same request still running"},
        422: {**_PROBLEM, "description": "Idempotency-Key already used for a different request"},
    },
)
async def reactivate_user(
    user_id: UUID,
    response: Response,
    actor: Annotated[Actor, Depends(require_permission("user:deactivate"))],
    container: ContainerDep,
    identity: IdentityDep,
    correlation_id: CorrelationDep,
    idempotency_key: IdempotencyKeyHeader,
) -> UserProfileResponse:
    result = await changes.reactivate_account(
        container.uow_factory,
        identity,
        actor=actor,
        target_id=user_id,
        key=idempotency_key,
        path=f"{PATH}/{user_id}/reactivate",
        now=container.clock(),
        correlation_id=correlation_id,
    )
    if result.replayed:
        response.headers["Idempotent-Replayed"] = "true"
    return UserProfileResponse.from_account(result.account)


def _birth_date(value: date | None, today: date) -> DateOfBirth | None:
    return DateOfBirth.of(value, today=today) if value is not None else None
