from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class Viewer:
    """Who is calling, from the access token."""

    user_id: UUID
    roles: frozenset[str]

    @property
    def is_patient(self) -> bool:
        return "PATIENT" in self.roles

    @property
    def is_doctor(self) -> bool:
        return "DOCTOR" in self.roles
