from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from uuid import UUID

from src.domain.errors import InvalidValueError

_MIN_BIRTH_YEAR = 1900
_EMAIL_MAX_LENGTH = 254
_NAME_MAX_LENGTH = 100

_EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_PHONE_SEPARATORS = re.compile(r"[\s.\-()]")
_E164_PATTERN = re.compile(r"\+[1-9]\d{6,14}")
_PERMISSION_PATTERN = re.compile(r"[a-z][a-z_]*:[a-z][a-z_]*(?::[a-z][a-z_]*)?")


# Enum for representing different roles in the system.
class RoleName(StrEnum):
    PATIENT = "PATIENT"
    DOCTOR = "DOCTOR"
    STAFF = "STAFF"
    ADMIN = "ADMIN"
    SUPER_ADMIN = "SUPER_ADMIN"

    @classmethod
    def parse(cls, raw: str) -> RoleName:
        try:
            return cls(raw.strip().upper())
        except ValueError:
            raise InvalidValueError("role", "unknown role name") from None


class AccountStatus(StrEnum):
    ACTIVE = "ACTIVE"
    DEACTIVATED = "DEACTIVATED"
    PENDING = "PENDING"


# Function for assigning staff to doctors or facilities.
# Without coupling services by using a foreign key.
class TargetKind(StrEnum):
    """Kind of external entity a staff member can be assigned to."""

    DOCTOR = "DOCTOR"
    FACILITY = "FACILITY"


# Centralized text validation and normalizing function.
# Helps to avoid code duplication and validation inconsistiencies across different value objects.
def _clean_text(field: str, raw: str, *, max_length: int) -> str:
    cleaned = " ".join(raw.split())
    if not cleaned:
        raise InvalidValueError(field, "must not be empty")
    if len(cleaned) > max_length:
        raise InvalidValueError(field, f"must be at most {max_length} characters")
    if any(unicodedata.category(char) == "Cc" for char in cleaned):
        raise InvalidValueError(field, "must not contain control characters")
    return cleaned


""" 
Classes representing value objects in domain layer.
Helps to encapsulate validation logic and ensure data integrity.
"""


@dataclass(frozen=True, slots=True)
class Email:
    """Normalised (trimmed, lowercase) email address. Also the username."""

    value: str

    def __post_init__(self) -> None:
        normalised = self.value.strip().lower()
        if len(normalised) > _EMAIL_MAX_LENGTH or not _EMAIL_PATTERN.fullmatch(normalised):
            raise InvalidValueError("email", "is not a valid email address")
        object.__setattr__(self, "value", normalised)

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True, slots=True)
class FullName:
    first_name: str
    last_name: str

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "first_name",
            _clean_text("first_name", self.first_name, max_length=_NAME_MAX_LENGTH),
        )
        object.__setattr__(
            self,
            "last_name",
            _clean_text("last_name", self.last_name, max_length=_NAME_MAX_LENGTH),
        )

    @property
    def display(self) -> str:
        return f"{self.first_name} {self.last_name}"


@dataclass(frozen=True, slots=True)
class PhoneNumber:
    """E.164 phone number. Spaces, dots, dashes and parentheses are stripped."""

    value: str

    def __post_init__(self) -> None:
        compact = _PHONE_SEPARATORS.sub("", self.value)
        if not _E164_PATTERN.fullmatch(compact):
            raise InvalidValueError("phone", "must be in international format (+<country><number>)")
        object.__setattr__(self, "value", compact)


@dataclass(frozen=True, slots=True)
class DateOfBirth:
    """Date of birth. Use ``of`` so the 'not in the future' rule gets an injected today."""

    value: date

    def __post_init__(self) -> None:
        if self.value.year < _MIN_BIRTH_YEAR:
            raise InvalidValueError("date_of_birth", f"must not be before {_MIN_BIRTH_YEAR}")

    @classmethod
    def of(cls, value: date, *, today: date) -> DateOfBirth:
        if value > today:
            raise InvalidValueError("date_of_birth", "must not be in the future")
        return cls(value)


@dataclass(frozen=True, slots=True)
class Permission:
    """Permission code ``resource:action`` or ``resource:action:scope`` (lowercase)."""

    code: str

    def __post_init__(self) -> None:
        if not _PERMISSION_PATTERN.fullmatch(self.code):
            raise InvalidValueError("permission", "must look like resource:action[:scope]")

    @property
    def resource(self) -> str:
        return self.code.split(":")[0]

    @property
    def action(self) -> str:
        return self.code.split(":")[1]

    @property
    def scope(self) -> str | None:
        parts = self.code.split(":")
        return parts[2] if len(parts) == 3 else None


@dataclass(frozen=True, slots=True)
class Actor:
    """Who performs a command. Built by the application layer from the JWT + DB."""

    user_id: UUID
    role: RoleName


@dataclass(frozen=True, slots=True, order=True)
class AssignmentTarget:
    """External reference (DoctorId or FacilityId). Never a foreign key."""

    kind: TargetKind
    target_id: UUID
