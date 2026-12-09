from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    """Identity established from a successfully verified access token."""

    subject: str
    claims: dict[str, Any]