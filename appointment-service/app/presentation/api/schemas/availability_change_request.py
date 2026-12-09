from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator, model_validator


class AffectedPeriodAPIRequest(BaseModel):
    """An interval affected by a doctor's availability change."""

    model_config = ConfigDict(extra="forbid")

    start_at: datetime
    end_at: datetime

    @field_validator("start_at", "end_at")
    @classmethod
    def validate_timezone_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Datetime values must include timezone information.")

        return value

    @model_validator(mode="after")
    def validate_period(self):
        if self.start_at >= self.end_at:
            raise ValueError("Period start must be earlier than period end.")

        return self


class AvailabilityChangeAPIRequest(BaseModel):
    """Request to process a doctor's affected availability periods."""

    model_config = ConfigDict(extra="forbid")

    operation_id: UUID
    affected_periods: list[AffectedPeriodAPIRequest]

    @model_validator(mode="after")
    def validate_affected_periods(self):
        if not self.affected_periods:
            raise ValueError("At least one affected period is required.")

        return self


class AvailabilityChangeAPIResponse(BaseModel):
    """Result of processing a doctor's availability change."""

    operation_id: UUID
    success: bool
    cancelled_appointment_ids: list[UUID]