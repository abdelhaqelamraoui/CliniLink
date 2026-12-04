"""Administrative staff-assignment endpoints (permission staff:assign)."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends

from src.application import staff_assignments as use_cases
from src.domain.value_objects import Actor
from src.interfaces.api.dependencies import (
    Container,
    get_container,
    get_correlation_id,
    require_permission,
)
from src.interfaces.api.schemas import ProblemDetails
from src.interfaces.api.staff_schemas import ReplaceAssignmentsRequest, StaffAssignmentsResponse

_PROBLEM: dict[str, Any] = {"model": ProblemDetails, "media_type": "application/problem+json"}

router = APIRouter(
    prefix="/api/v1/admin/staff",
    tags=["admin: staff assignments"],
    responses={
        401: {**_PROBLEM, "description": "Missing, invalid or expired access token"},
        403: {**_PROBLEM, "description": "The caller is not allowed to do this"},
        404: {**_PROBLEM, "description": "No such account"},
    },
)

ContainerDep = Annotated[Container, Depends(get_container)]
CorrelationDep = Annotated[str, Depends(get_correlation_id)]


@router.get(
    "/{staff_id}/assignments",
    response_model=StaffAssignmentsResponse,
    dependencies=[Depends(require_permission("staff:assign"))],
    summary="Read the doctors and facilities a staff member works for",
    description=(
        "Needs permission `staff:assign` (ADMIN, SUPER_ADMIN). Accounts that are not STAFF "
        "simply have an empty set. `version` starts at 0."
    ),
)
async def read_assignments(staff_id: UUID, container: ContainerDep) -> StaffAssignmentsResponse:
    view = await use_cases.get_staff_assignments(container.uow_factory, staff_id)
    return StaffAssignmentsResponse.from_view(view)


@router.put(
    "/{staff_id}/assignments",
    response_model=StaffAssignmentsResponse,
    summary="Replace the doctors and facilities a staff member works for",
    description=(
        "Needs permission `staff:assign`. Send the COMPLETE new set: targets that are missing "
        "are removed. Emits `StaffAssigned` / `StaffUnassigned` per changed target. "
        "Only an ACTIVE STAFF account may receive targets; an empty set is always allowed. "
        "Doctor and facility ids are external references and are not verified here. "
        "Repeating the same request changes nothing."
    ),
    responses={
        400: {**_PROBLEM, "description": "Validation failed, or the account is not STAFF"},
        403: {**_PROBLEM, "description": "Not allowed, or the account is deactivated"},
        409: {**_PROBLEM, "description": "Stale `version`"},
    },
)
async def replace_assignments(
    staff_id: UUID,
    body: ReplaceAssignmentsRequest,
    actor: Annotated[Actor, Depends(require_permission("staff:assign"))],
    container: ContainerDep,
    correlation_id: CorrelationDep,
) -> StaffAssignmentsResponse:
    view = await use_cases.replace_staff_assignments(
        container.uow_factory,
        actor=actor,
        staff_id=staff_id,
        targets=[target.to_domain() for target in body.targets],
        expected_version=body.version,
        now=container.clock(),
        correlation_id=correlation_id,
    )
    return StaffAssignmentsResponse.from_view(view)
