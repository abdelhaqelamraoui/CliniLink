from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class Camel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel, populate_by_name=True, extra="forbid"
    )


class CreateAppointmentAPIRequest(Camel):
    """The patient is the caller (from the token)."""

    doctor_id: UUID = Field(description="Doctor id (user-auth account id)")
    start: datetime = Field(
        description="Slot start. Without an offset it is clinic time (Europe/Paris).",
        examples=["2026-12-14T09:30:00+01:00"],
    )
    reason: str | None = Field(default=None, max_length=500)


class CancelAppointmentAPIRequest(Camel):
    reason: str | None = Field(default=None, max_length=500)


class RescheduleAppointmentAPIRequest(Camel):
    start: datetime = Field(description="New slot start (same doctor)")
