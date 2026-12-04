"""HTTP DTOs of the administrative endpoints."""

from __future__ import annotations

from datetime import date
from math import ceil

from pydantic import BaseModel, ConfigDict, Field

from src.domain.repositories import UserPage
from src.domain.value_objects import RoleName
from src.interfaces.api.schemas import UserProfileResponse


class CreateUserRequest(BaseModel):
    """An administrator creates an account for a doctor, staff member or administrator."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=254, examples=["new.doctor@clinilink.test"])
    first_name: str = Field(min_length=1, max_length=100, examples=["New"])
    last_name: str = Field(min_length=1, max_length=100, examples=["Doctor"])
    role: RoleName = Field(
        description="ADMIN may create DOCTOR and STAFF; SUPER_ADMIN may create any role."
    )
    phone: str | None = Field(default=None, max_length=32, examples=["+33612345678"])
    date_of_birth: date | None = Field(default=None, examples=["1985-03-02"])


class ChangeRoleRequest(BaseModel):
    """Replace the single role of an account."""

    model_config = ConfigDict(extra="forbid")

    role: RoleName = Field(
        description="ADMIN may assign DOCTOR and STAFF; SUPER_ADMIN may assign any role."
    )
    version: int | None = Field(
        default=None,
        ge=1,
        description="Optional optimistic lock: the account version you last read. Mismatch gives 409.",
    )


class CreatedUserResponse(UserProfileResponse):
    setup_email_sent: bool = Field(
        description="False when the account exists but the set-password e-mail could not be sent."
    )


class Pagination(BaseModel):
    page: int
    limit: int
    total_records: int
    total_pages: int


class UserPageResponse(BaseModel):
    data: list[UserProfileResponse]
    pagination: Pagination

    @classmethod
    def from_page(cls, result: UserPage, *, page: int, limit: int) -> UserPageResponse:
        return cls(
            data=[UserProfileResponse.from_account(account) for account in result.items],
            pagination=Pagination(
                page=page,
                limit=limit,
                total_records=result.total,
                total_pages=ceil(result.total / limit),
            ),
        )
