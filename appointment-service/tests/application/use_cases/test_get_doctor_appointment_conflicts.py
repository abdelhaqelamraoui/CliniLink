from datetime import datetime, timezone
from uuid import uuid4

import pytest

from app.application.dto.get_doctor_appointment_conflicts_request import (
    GetDoctorAppointmentConflictsRequest,
)
from app.application.use_cases.get_doctor_appointment_conflicts import (
    GetDoctorAppointmentConflictsUseCase,
)


class FakeAppointmentRepository:
    def __init__(self, overlapping_appointments=None):
        self.overlapping_appointments = overlapping_appointments or []
        self.received_arguments = None

    def find_reserved_overlapping_period(
        self,
        doctor_id,
        start_at,
        end_at,
    ):
        self.received_arguments = (doctor_id, start_at, end_at)
        return self.overlapping_appointments


def create_request():
    return GetDoctorAppointmentConflictsRequest(
        doctor_id=uuid4(),
        start_at=datetime(2027, 3, 15, 10, 0, tzinfo=timezone.utc),
        end_at=datetime(2027, 3, 15, 11, 0, tzinfo=timezone.utc),
    )


def test_returns_true_when_reserved_appointments_overlap():
    repository = FakeAppointmentRepository(
        overlapping_appointments=[object()]
    )
    use_case = GetDoctorAppointmentConflictsUseCase(repository)
    request = create_request()

    result = use_case.execute(request)

    assert result is True
    assert repository.received_arguments == (
        request.doctor_id,
        request.start_at,
        request.end_at,
    )


def test_returns_false_when_no_reserved_appointments_overlap():
    repository = FakeAppointmentRepository()
    use_case = GetDoctorAppointmentConflictsUseCase(repository)

    result = use_case.execute(create_request())

    assert result is False


def test_returns_true_when_multiple_appointments_overlap():
    repository = FakeAppointmentRepository(
        overlapping_appointments=[object(), object()]
    )
    use_case = GetDoctorAppointmentConflictsUseCase(repository)

    result = use_case.execute(create_request())

    assert result is True


def test_request_rejects_naive_datetimes():
    with pytest.raises(
        ValueError,
        match="Period datetimes must be timezone-aware",
    ):
        GetDoctorAppointmentConflictsRequest(
            doctor_id=uuid4(),
            start_at=datetime(2027, 3, 15, 10, 0),
            end_at=datetime(2027, 3, 15, 11, 0),
        )


def test_request_rejects_invalid_time_period():
    with pytest.raises(
        ValueError,
        match="Period start must be earlier than period end",
    ):
        GetDoctorAppointmentConflictsRequest(
            doctor_id=uuid4(),
            start_at=datetime(2027, 3, 15, 11, 0, tzinfo=timezone.utc),
            end_at=datetime(2027, 3, 15, 10, 0, tzinfo=timezone.utc),
        )