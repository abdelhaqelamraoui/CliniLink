from datetime import datetime
from uuid import uuid4

import pytest

from app.application.ports.event_publisher import EventPublisher
from app.domain.events.doctor_absence_recorded import DoctorAbsenceRecorded


class FakeEventPublisher(EventPublisher):
    """Test implementation of the EventPublisher contract."""

    def __init__(self) -> None:
        self.published_events: list[DoctorAbsenceRecorded] = []

    def publish(self, event: DoctorAbsenceRecorded) -> None:
        self.published_events.append(event)


def test_event_publisher_is_abstract() -> None:
    with pytest.raises(TypeError):
        EventPublisher()


def test_event_publisher_publishes_doctor_absence_event() -> None:
    publisher = FakeEventPublisher()

    event = DoctorAbsenceRecorded(
        doctor_id=uuid4(),
        absence_id=uuid4(),
        start_date=datetime(2026, 12, 10, 9, 0),
        end_date=datetime(2026, 12, 12, 17, 0),
        reason="Annual leave",
    )

    publisher.publish(event)

    assert len(publisher.published_events) == 1
    assert publisher.published_events[0] == event


def test_event_publisher_starts_with_no_published_events() -> None:
    publisher = FakeEventPublisher()

    assert publisher.published_events == []
