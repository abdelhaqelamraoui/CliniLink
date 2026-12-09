from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID


@dataclass(frozen=True)
class OutboxEvent:
    """Application-level event envelope stored for asynchronous publishing."""

    event_id: UUID
    event_type: str
    event_version: int
    aggregate_id: UUID
    aggregate_version: int
    occurred_at: datetime
    correlation_id: str
    producer: str
    payload: dict[str, Any]