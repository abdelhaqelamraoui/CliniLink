from collections.abc import Mapping

import pytest

from app.application.ports.event_publisher import EventPublisher


class FakeEventPublisher(EventPublisher):
    """Test implementation of the EventPublisher contract."""

    def __init__(self) -> None:
        self.published_messages: list[tuple[Mapping[str, object], str]] = []

    def publish(
        self,
        envelope: Mapping[str, object],
        routing_key: str,
    ) -> None:
        self.published_messages.append((envelope, routing_key))


def test_event_publisher_is_abstract() -> None:
    with pytest.raises(TypeError):
        EventPublisher()


def test_event_publisher_publishes_envelope_and_routing_key() -> None:
    publisher = FakeEventPublisher()
    envelope = {
        "event_id": "event-123",
        "event_type": "DoctorAbsenceRecorded",
        "event_version": 1,
        "payload": {"doctor_id": "doctor-123"},
    }

    publisher.publish(envelope, "doctor.absence_recorded")

    assert publisher.published_messages == [(envelope, "doctor.absence_recorded")]


def test_event_publisher_starts_with_no_published_messages() -> None:
    publisher = FakeEventPublisher()

    assert publisher.published_messages == []
