"""Which outbox events user-auth-service publishes, and under which contract.

The contracts are shared/events/event-catalog.md and shared/events/schemas/. The only event
they define for user-auth-service is `user.registered` (UserRegistered); the other domain
events stay in the outbox and are not published (no approved contract, see
docs/messaging/current-architecture-analysis.md section 4).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class EventContract:
    event_type: str  # the envelope's event_type and the AMQP `type`
    routing_key: str  # the schema's x-routing-key
    payload_fields: tuple[str, ...]  # the schema's payload properties; nothing else is sent

    def payload(self, domain_payload: dict[str, Any]) -> dict[str, Any]:
        return {field: domain_payload[field] for field in self.payload_fields}


# Domain event type (outbox_events.event_type) -> published contract.
PUBLISHED_EVENTS: dict[str, EventContract] = {
    # shared/events/schemas/user/user-registered.schema.json
    "UserAccountCreated": EventContract(
        event_type="UserRegistered",
        routing_key="user.registered",
        payload_fields=("user_id", "role"),
    ),
}


def contract_for(event_type: str) -> EventContract:
    """The published contract of a domain event type."""
    try:
        return PUBLISHED_EVENTS[event_type]
    except KeyError as exc:
        raise ValueError(f"Unsupported outbox event_type: {event_type}") from exc


def routing_key_for(event_type: str) -> str:
    """Resolve the RabbitMQ topic routing key for a domain event type."""
    return contract_for(event_type).routing_key
