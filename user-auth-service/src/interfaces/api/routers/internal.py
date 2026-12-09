"""Read-only endpoints for other CliniLink services. Never route these through the gateway."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from src.application import internal_queries as queries
from src.interfaces.api.dependencies import Container, get_container
from src.interfaces.api.internal_auth import require_internal_caller
from src.interfaces.api.schemas import ProblemDetails
from src.interfaces.api.staff_schemas import (
    AuthorizationContextResponse,
    ContactResponse,
    StaffSnapshotResponse,
)

_PROBLEM: dict[str, Any] = {"model": ProblemDetails, "media_type": "application/problem+json"}

router = APIRouter(
    prefix="/internal/v1",
    tags=["internal (service to service)"],
    dependencies=[Depends(require_internal_caller)],
    responses={
        401: {
            **_PROBLEM,
            "description": "No allowed service-account token and no valid internal key",
        }
    },
)

ContainerDep = Annotated[Container, Depends(get_container)]


@router.get(
    "/users/{user_id}/authorization-context",
    response_model=AuthorizationContextResponse,
    summary="Status, role, permissions and staff assignments of a user",
    description=(
        "Read-only. Deny by default: for a non-ACTIVE account `permissions` and "
        "`staff_assignments` are empty. Contains no personal data."
    ),
    responses={404: {**_PROBLEM, "description": "No such account"}},
)
async def authorization_context(
    user_id: UUID, container: ContainerDep
) -> AuthorizationContextResponse:
    context = await queries.get_authorization_context(
        container.uow_factory, container.policy, user_id
    )
    return AuthorizationContextResponse.from_context(context)


@router.get(
    "/users/{user_id}/contact",
    response_model=ContactResponse,
    summary="How to reach a user: email and name",
    description=(
        "For notification-service, which receives events that carry identifiers only. "
        "Deny by default: `email` is null unless the account is ACTIVE. Callers may cache the "
        "answer for a few minutes but must not keep a copy."
    ),
    responses={404: {**_PROBLEM, "description": "No such account"}},
)
async def contact(user_id: UUID, container: ContainerDep) -> ContactResponse:
    return ContactResponse.from_contact(await queries.get_contact(container.uow_factory, user_id))


@router.get(
    "/staff-assignments",
    response_model=StaffSnapshotResponse,
    summary="Bootstrap snapshot of every staff assignment",
    description=(
        "For MS3's local read model. Ordered by staff id. After loading it, apply "
        "`StaffAssigned` / `StaffUnassigned` events whose `aggregate_version` is greater than "
        "the row's `version`. Only staff with at least one target are listed."
    ),
)
async def staff_assignments_snapshot(
    container: ContainerDep,
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> StaffSnapshotResponse:
    result = await queries.staff_assignment_snapshot(container.uow_factory, page=page, limit=limit)
    return StaffSnapshotResponse.from_page(
        result, page=page, limit=limit, generated_at=container.clock()
    )
