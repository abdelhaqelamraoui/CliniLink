"""HTTP DTOs (Pydantic lives here only; the domain never imports it)."""

from __future__ import annotations

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from src.domain.user_account import UserAccount


class ProblemError(BaseModel):
    field: str
    message: str


class ProblemDetails(BaseModel):
    """RFC 7807 problem document with CliniLink extensions."""

    type: str = Field(examples=["https://clinilink.com/errors/validation-failed"])
    title: str = Field(examples=["Validation Failed"])
    status: int = Field(examples=[400])
    code: str = Field(examples=["VALIDATION_FAILED"])
    detail: str
    instance: str = Field(examples=["/api/v1/users/me"])
    correlation_id: str
    errors: list[ProblemError] | None = None


class ProvisionProfileRequest(BaseModel):
    """Optional extras for first-time provisioning. Name and email come from the token."""

    model_config = ConfigDict(extra="forbid")

    phone: str | None = Field(default=None, max_length=32, examples=["+33612345678"])
    date_of_birth: date | None = Field(default=None, examples=["1990-05-17"])


class UpdateProfileRequest(BaseModel):
    """Full replacement of the editable fields. The email cannot be changed."""

    model_config = ConfigDict(extra="forbid")

    first_name: str = Field(min_length=1, max_length=100, examples=["Pauline"])
    last_name: str = Field(min_length=1, max_length=100, examples=["Martin"])
    phone: str | None = Field(default=None, max_length=32, examples=["+33612345678"])
    date_of_birth: date | None = Field(default=None, examples=["1990-05-17"])
    version: int | None = Field(
        default=None,
        ge=1,
        description="Optional optimistic lock: the version you last read. Mismatch gives 409.",
    )


class UserProfileResponse(BaseModel):
    id: UUID
    email: str
    first_name: str
    last_name: str
    phone: str | None
    date_of_birth: date | None
    role: str
    status: str
    version: int
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_account(cls, account: UserAccount) -> UserProfileResponse:
        return cls(
            id=account.id,
            email=account.email.value,
            first_name=account.full_name.first_name,
            last_name=account.full_name.last_name,
            phone=account.phone.value if account.phone else None,
            date_of_birth=account.date_of_birth.value if account.date_of_birth else None,
            role=account.role.value,
            status=account.status.value,
            version=account.version,
            created_at=account.created_at,
            updated_at=account.updated_at,
        )
