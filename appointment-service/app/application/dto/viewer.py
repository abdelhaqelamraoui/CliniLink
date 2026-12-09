from dataclasses import dataclass
from uuid import UUID

STAFF_ROLES = frozenset({"STAFF", "ADMIN", "SUPER_ADMIN"})


@dataclass(frozen=True, slots=True)
class Viewer:
    """Who is calling, from the access token."""

    user_id: UUID
    roles: frozenset[str]
    name: str = ""

    @property
    def is_staff(self) -> bool:
        return bool(self.roles & STAFF_ROLES)

    @property
    def is_doctor(self) -> bool:
        return "DOCTOR" in self.roles

    @property
    def is_patient(self) -> bool:
        return "PATIENT" in self.roles
