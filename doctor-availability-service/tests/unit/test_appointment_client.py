from datetime import time
from inspect import isabstract
from uuid import UUID, uuid4

from app.application.ports.appointment_client import AppointmentClient
from app.domain.entities.availability import Availability, DayOfWeek


class FakeAppointmentClient(AppointmentClient):
    def __init__(self, cancelled_ids: list[UUID]) -> None:
        self.cancelled_ids = cancelled_ids
        self.received_doctor_id = None
        self.received_rules = None

    def cancel_conflicting_appointments(
        self,
        doctor_id: UUID,
        availability_rules: list[Availability],
    ) -> list[UUID]:
        self.received_doctor_id = doctor_id
        self.received_rules = availability_rules
        return self.cancelled_ids


def test_appointment_client_is_abstract() -> None:
    assert isabstract(AppointmentClient)


def test_cancellation_receives_complete_schedule_and_returns_ids() -> None:
    doctor_id = uuid4()
    cancelled_id = uuid4()

    availability_rules = [
        Availability(
            id=uuid4(),
            day=DayOfWeek.MONDAY,
            start_time=time(9, 0),
            end_time=time(12, 0),
            slot_duration=30,
        ),
        Availability(
            id=uuid4(),
            day=DayOfWeek.WEDNESDAY,
            start_time=time(14, 0),
            end_time=time(18, 0),
            slot_duration=30,
        ),
    ]

    client = FakeAppointmentClient([cancelled_id])

    result = client.cancel_conflicting_appointments(
        doctor_id,
        availability_rules,
    )

    assert client.received_doctor_id == doctor_id
    assert client.received_rules == availability_rules
    assert result == [cancelled_id]


def test_cancellation_returns_empty_list_when_no_conflicts() -> None:
    client = FakeAppointmentClient([])
    doctor_id = uuid4()

    result = client.cancel_conflicting_appointments(
        doctor_id,
        [],
    )

    assert result == []
