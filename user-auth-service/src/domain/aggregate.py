from __future__ import annotations

from datetime import datetime

from src.domain.errors import InvalidValueError
from src.domain.events import DomainEvent


# Function to ensure that timewstamps contain timezone info before being accepted.
def require_aware(moment: datetime) -> None:
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise InvalidValueError("timestamp", "must be timezone-aware")


# Provides a reusable base class for domain aggregates and centralizes common aggregate behavior.
class AggregateRoot:
    def __init__(self, version: int = 0) -> None:
        if version < 0:
            raise InvalidValueError("version", "must not be negative")
        self._version = version
        self._persisted_version = version
        self._events: list[DomainEvent] = []

    @property
    def version(self) -> int:
        return self._version

    @property
    def persisted_version(self) -> int:
        return self._persisted_version

    def mark_persisted(self) -> None:
        self._persisted_version = self._version

    def pull_events(self) -> list[DomainEvent]:
        events, self._events = self._events, []
        return events

    def _bump(self) -> int:
        self._version += 1
        return self._version

    def _raise(self, event: DomainEvent) -> None:
        self._events.append(event)
