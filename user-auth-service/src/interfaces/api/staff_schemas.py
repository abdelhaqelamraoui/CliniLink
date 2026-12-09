"""HTTP DTOs for staff assignments and the internal endpoints."""

from __future__ import annotations

from datetime import datetime
from math import ceil
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from src.application.internal_queries import AuthorizationContext, Contact, SnapshotPage
from src.application.staff_assignments import StaffAssignmentsView
from src.domain.value_objects import AssignmentTarget, TargetKind
from src.interfaces.api.admin_schemas import Pagination

MAX_TARGETS = 200


class TargetRef(BaseModel):
    """A doctor or facility the staff member works for (an EXTERNAL id owned by MS2)."""

    model_config = ConfigDict(extra="forbid")

    kind: TargetKind
    id: UUID

    def to_domain(self) -> AssignmentTarget:
        return AssignmentTarget(self.kind, self.id)

    @classmethod
    def from_domain(cls, target: AssignmentTarget) -> TargetRef:
        return cls(kind=target.kind, id=target.target_id)


class ReplaceAssignmentsRequest(BaseModel):
    """The COMPLETE new set of targets. Targets missing from it are removed."""

    model_config = ConfigDict(extra="forbid")

    targets: list[TargetRef] = Field(max_length=MAX_TARGETS)
    version: int | None = Field(
        default=None,
        ge=0,
        description="Optional optimistic lock: the `version` you last read (0 = never assigned).",
    )


class StaffAssignmentsResponse(BaseModel):
    staff_user_id: UUID
    targets: list[TargetRef]
    version: int

    @classmethod
    def from_view(cls, view: StaffAssignmentsView) -> StaffAssignmentsResponse:
        return cls(
            staff_user_id=view.staff_user_id,
            targets=[TargetRef.from_domain(target) for target in view.targets],
            version=view.version,
        )


class AuthorizationContextResponse(BaseModel):
    user_id: UUID
    status: str
    roles: list[str]
    permissions: list[str] = Field(description="Empty unless the account is ACTIVE.")
    version: int = Field(description="Version of the user account.")
    staff_assignments: list[TargetRef] = Field(
        description="STAFF accounts only, and only while ACTIVE."
    )
    staff_assignments_version: int

    @classmethod
    def from_context(cls, context: AuthorizationContext) -> AuthorizationContextResponse:
        return cls(
            user_id=context.user_id,
            status=context.status.value,
            roles=[role.value for role in context.roles],
            permissions=list(context.permissions),
            version=context.version,
            staff_assignments=[TargetRef.from_domain(t) for t in context.staff_assignments],
            staff_assignments_version=context.staff_assignments_version,
        )


class StaffSnapshotItem(BaseModel):
    staff_user_id: UUID
    status: str = Field(description="Account status; ignore the targets unless it is ACTIVE.")
    version: int = Field(description="aggregate_version of the staff_assignment stream.")
    targets: list[TargetRef]


class StaffSnapshotResponse(BaseModel):
    generated_at: datetime
    data: list[StaffSnapshotItem]
    pagination: Pagination

    @classmethod
    def from_page(
        cls, result: SnapshotPage, *, page: int, limit: int, generated_at: datetime
    ) -> StaffSnapshotResponse:
        return cls(
            generated_at=generated_at,
            data=[
                StaffSnapshotItem(
                    staff_user_id=row.staff_user_id,
                    status=row.status.value,
                    version=row.version,
                    targets=[TargetRef.from_domain(target) for target in row.targets],
                )
                for row in result.rows
            ],
            pagination=Pagination(
                page=page,
                limit=limit,
                total_records=result.total,
                total_pages=ceil(result.total / limit),
            ),
        )


class ContactResponse(BaseModel):
    user_id: UUID
    status: str
    email: str | None = Field(description="Null unless the account is ACTIVE.")
    first_name: str
    last_name: str

    @classmethod
    def from_contact(cls, contact: Contact) -> ContactResponse:
        return cls(
            user_id=contact.user_id,
            status=contact.status.value,
            email=contact.email,
            first_name=contact.first_name,
            last_name=contact.last_name,
        )
