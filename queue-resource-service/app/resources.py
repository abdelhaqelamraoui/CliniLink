"""Resources (rooms, equipment, labs) that have their own queue (FR20).

Reads are public: waiting-room screens and the booking pages show resource names. Administrators
(ADMIN, SUPER_ADMIN) add, edit and delete resources; staff may only change a resource's status.
"""
import logging
import uuid

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.auth import Principal, current_principal
from app.db import get_session
from app.errors import ProblemError
from app.models import Resource, ResourceStatus, ResourceType
from app.schemas import ProblemDetails

log = logging.getLogger(__name__)

ADMIN_ROLES = frozenset({"ADMIN", "SUPER_ADMIN"})


class _Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class ResourceIn(_Camel):
    facility_id: uuid.UUID
    name: str = Field(min_length=1, max_length=100)
    type: ResourceType


class ResourcePatch(_Camel):
    """Staff may change `status` only; administrators may change every field."""

    facility_id: uuid.UUID | None = None
    name: str | None = Field(default=None, min_length=1, max_length=100)
    type: ResourceType | None = None
    status: ResourceStatus | None = None


class ResourceOut(_Camel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, from_attributes=True)

    id: uuid.UUID
    facility_id: uuid.UUID
    name: str
    type: ResourceType
    status: ResourceStatus


def _problems(*codes: tuple[int, str]) -> dict:
    return {status: {"model": ProblemDetails, "description": desc} for status, desc in codes}


AUTH = ((401, "Missing or invalid token (UNAUTHORIZED)"), (403, "Not allowed for this role (FORBIDDEN)"))
NOT_FOUND = (404, "Unknown resource (RESOURCE_NOT_FOUND)")
EXISTS = (409, "The facility already has a resource with this name (RESOURCE_EXISTS)")

router = APIRouter(prefix="/api/v1/resources", tags=["resources"],
                   responses=_problems((400, "Invalid parameter (VALIDATION_FAILED)")))


def _forbidden(detail: str) -> ProblemError:
    return ProblemError(403, "FORBIDDEN", "Forbidden", detail)


def _require_admin(viewer: Principal) -> None:
    if not viewer.roles & ADMIN_ROLES:
        raise _forbidden("Only ADMIN or SUPER_ADMIN may do this.")


async def _load(s: AsyncSession, resource_id: uuid.UUID) -> Resource:
    resource = await s.get(Resource, resource_id)
    if resource is None:
        raise ProblemError(404, "RESOURCE_NOT_FOUND", "Resource Not Found", f"No resource {resource_id}.")
    return resource


async def _commit(s: AsyncSession) -> None:
    try:
        await s.commit()
    except IntegrityError:
        await s.rollback()
        raise ProblemError(409, "RESOURCE_EXISTS", "Resource Exists",
                           "The facility already has a resource with this name.")


@router.get("", response_model=list[ResourceOut], response_model_by_alias=True,
            summary="Resources, optionally of one facility (public)")
async def list_resources(facility_id: uuid.UUID | None = Query(default=None, alias="facilityId"),
                         s: AsyncSession = Depends(get_session)):
    stmt = select(Resource).order_by(Resource.name)
    if facility_id:
        stmt = stmt.where(Resource.facility_id == facility_id)
    return list((await s.scalars(stmt)).all())


@router.get("/{resource_id}", response_model=ResourceOut, response_model_by_alias=True,
            summary="One resource (public)", responses=_problems(NOT_FOUND))
async def get_resource(resource_id: uuid.UUID, s: AsyncSession = Depends(get_session)):
    return await _load(s, resource_id)


@router.post("", response_model=ResourceOut, response_model_by_alias=True, status_code=201,
             summary="Add a resource (ADMIN)", responses=_problems(*AUTH, EXISTS))
async def create_resource(body: ResourceIn, viewer: Principal = Depends(current_principal),
                          s: AsyncSession = Depends(get_session)):
    _require_admin(viewer)
    resource = Resource(id=uuid.uuid4(), facility_id=body.facility_id, name=body.name.strip(),
                        type=body.type, status=ResourceStatus.AVAILABLE)
    s.add(resource)
    await _commit(s)
    log.info("resource %s created by %s", resource.id, viewer.user_id)
    return resource


@router.patch("/{resource_id}", response_model=ResourceOut, response_model_by_alias=True,
              summary="Change a resource (status: STAFF; other fields: ADMIN)",
              responses=_problems(*AUTH, NOT_FOUND, EXISTS))
async def update_resource(resource_id: uuid.UUID, body: ResourcePatch,
                          viewer: Principal = Depends(current_principal),
                          s: AsyncSession = Depends(get_session)):
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    if changes.keys() - {"status"}:
        _require_admin(viewer)
    elif not viewer.is_staff:
        raise _forbidden("Only STAFF, ADMIN or SUPER_ADMIN may change a resource's status.")
    resource = await _load(s, resource_id)
    for field, value in changes.items():
        setattr(resource, field, value.strip() if field == "name" else value)
    await _commit(s)
    await s.refresh(resource)
    return resource


@router.delete("/{resource_id}", status_code=204, summary="Delete a resource (ADMIN)",
               responses=_problems(*AUTH, NOT_FOUND))
async def delete_resource(resource_id: uuid.UUID, viewer: Principal = Depends(current_principal),
                          s: AsyncSession = Depends(get_session)):
    _require_admin(viewer)
    await s.delete(await _load(s, resource_id))
    await s.commit()
    return Response(status_code=204)


# ------------------------------------------------------------------ dev data

def _id(n: str) -> uuid.UUID:
    return uuid.UUID(f"00000000-0000-4000-8000-{n}")


# Same facility ids as doctor-availability-service's dev seed.
DEV_RESOURCES = [
    (_id("003000000001"), _id("004000000001"), "Radiology room 1", ResourceType.ROOM, ResourceStatus.IN_USE),
    (_id("003000000002"), _id("004000000001"), "Ultrasound scanner", ResourceType.EQUIPMENT, ResourceStatus.MAINTENANCE),
    (_id("003000000003"), _id("004000000002"), "MRI scanner", ResourceType.EQUIPMENT, ResourceStatus.IN_USE),
    (_id("003000000004"), _id("004000000004"), "Blood test lab", ResourceType.LAB, ResourceStatus.AVAILABLE),
    (_id("003000000005"), _id("004000000003"), "Consultation room 3", ResourceType.ROOM, ResourceStatus.AVAILABLE),
]


async def seed_dev_resources(session_factory: async_sessionmaker) -> None:
    """Dev only (SEED_DEV_DATA=true): adds the demo resources that are missing."""
    async with session_factory() as s:
        added = 0
        for rid, fid, name, type_, status in DEV_RESOURCES:
            if await s.get(Resource, rid) is None:
                s.add(Resource(id=rid, facility_id=fid, name=name, type=type_, status=status))
                added += 1
        try:
            await s.commit()
        except IntegrityError:  # another instance seeded at the same time
            await s.rollback()
            return
        if added:
            log.info("seeded %d dev resources", added)
