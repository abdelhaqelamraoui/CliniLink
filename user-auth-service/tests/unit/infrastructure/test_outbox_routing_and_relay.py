"""Unit tests for outbox topic routing, message headers, and relay configuration."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest

from src.domain.events import StaffAssigned, UserAccountCreated
from src.infrastructure.messaging.relay import OutboundMessage, OutboxRelay, RelayConfig
from src.infrastructure.messaging.routing import routing_key_for
from src.infrastructure.persistence.models import OutboxEventModel


class RecordingPublisher:
    def __init__(self, *, fail_times: int = 0) -> None:
        self.messages: list[OutboundMessage] = []
        self._fail_times = fail_times

    async def publish(self, message: OutboundMessage) -> None:
        if self._fail_times > 0:
            self._fail_times -= 1
            raise RuntimeError("broker unavailable")
        self.messages.append(message)


def test_event_routing_keys_match_topic_bindings() -> None:
    assert routing_key_for("UserAccountCreated") == "user.account.created"
    assert routing_key_for("UserProfileUpdated") == "user.profile.updated"
    assert routing_key_for("UserRoleChanged") == "user.role.changed"
    assert routing_key_for("UserDeactivated") == "user.deactivated"
    assert routing_key_for("UserReactivated") == "user.reactivated"
    assert routing_key_for("StaffAssigned") == "staff.assigned"
    assert routing_key_for("StaffUnassigned") == "staff.unassigned"


def test_unknown_event_type_raises_value_error() -> None:
    with pytest.raises(ValueError, match="Unsupported outbox event_type"):
        routing_key_for("UnknownEvent")


def test_default_relay_config() -> None:
    cfg = RelayConfig()
    assert cfg.exchange == "clinilink.events"
    assert cfg.dlx_exchange == "clinilink.dlx"
    assert cfg.max_attempts == 5
    assert cfg.consumer_name == "user-auth-outbox-relay"


def test_build_headers_includes_correlation_id_when_present() -> None:
    now = datetime(2026, 12, 5, 14, 0, tzinfo=UTC)
    ev = UserAccountCreated(
        aggregate_id=uuid4(),
        aggregate_version=1,
        occurred_at=now,
        email="alice@clinilink.test",
        first_name="Alice",
        last_name="Martin",
        role="PATIENT",
        created_by=None,
    )
    row = OutboxEventModel(
        id=ev.event_id,
        aggregate_type="user",
        aggregate_id=ev.aggregate_id,
        aggregate_version=ev.aggregate_version,
        event_type=ev.event_type,
        event_version=1,
        payload=ev.payload(),
        correlation_id="corr-123",
        occurred_at=now,
        attempts=0,
        last_error=None,
    )
    relay = OutboxRelay(session_factory=None, publisher=RecordingPublisher())  # type: ignore[arg-type]
    headers = relay._build_headers(row)
    assert headers["event_type"] == "UserAccountCreated"
    assert headers["aggregate_type"] == "user"
    assert headers["X-Correlation-ID"] == "corr-123"


def test_staff_event_payload_and_routing_key() -> None:
    now = datetime(2026, 12, 5, 14, 0, tzinfo=UTC)
    staff_id: UUID = uuid4()
    target_id: UUID = uuid4()
    actor_id: UUID = uuid4()
    ev = StaffAssigned(
        aggregate_id=staff_id,
        aggregate_version=1,
        occurred_at=now,
        target_kind="DOCTOR",
        target_id=target_id,
        assigned_by=actor_id,
    )
    payload: dict[str, Any] = ev.payload()
    assert routing_key_for(ev.event_type) == "staff.assigned"
    assert payload["staff_user_id"] == str(staff_id)
    assert payload["target_id"] == str(target_id)


@pytest.mark.asyncio
async def test_recording_publisher_retries_then_succeeds() -> None:
    pub = RecordingPublisher(fail_times=1)
    msg = OutboundMessage(
        message_id=uuid4(),
        exchange="clinilink.events",
        routing_key="user.account.created",
        payload={"user_id": "123"},
        headers={"X-Correlation-ID": "corr-abc"},
        occurred_at=datetime.now(UTC),
        event_version=1,
    )
    with pytest.raises(RuntimeError, match="broker unavailable"):
        await pub.publish(msg)
    await pub.publish(msg)
    assert len(pub.messages) == 1
    assert pub.messages[0].headers["X-Correlation-ID"] == "corr-abc"