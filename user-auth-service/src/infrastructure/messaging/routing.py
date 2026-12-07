"""Topic routing key mapping for CliniLink outbox events."""

from __future__ import annotations

EVENT_ROUTING_KEYS: dict[str, str] = {
    "UserAccountCreated": "user.account.created",
    "UserProfileUpdated": "user.profile.updated",
    "UserRoleChanged": "user.role.changed",
    "UserDeactivated": "user.deactivated",
    "UserReactivated": "user.reactivated",
    "StaffAssigned": "staff.assigned",
    "StaffUnassigned": "staff.unassigned",
}


def routing_key_for(event_type: str) -> str:
    """Resolve the RabbitMQ topic routing key for a domain event type."""
    try:
        return EVENT_ROUTING_KEYS[event_type]
    except KeyError as exc:
        raise ValueError(f"Unsupported outbox event_type: {event_type}") from exc