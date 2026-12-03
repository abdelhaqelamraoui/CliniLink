from datetime import datetime, timezone
from uuid import uuid4

import pytest

from app.application.dto.create_appointment_request import (
    CreateAppointmentRequest,
)


def test_create_appointment_request_stores_provided_data():
    patient_id = uuid4()
    doctor_id = uuid4()
    facility_id = uuid4()

    start_at = datetime(2027, 3, 1, 10, 0, tzinfo=timezone.utc)
    end_at = datetime(2027, 3, 1, 10, 30, tzinfo=timezone.utc)

    request = CreateAppointmentRequest(
        patient_id=patient_id,
        doctor_id=doctor_id,
        facility_id=facility_id,
        start_at=start_at,
        end_at=end_at,
    )

    assert request.patient_id == patient_id
    assert request.doctor_id == doctor_id
    assert request.facility_id == facility_id
    assert request.start_at == start_at
    assert request.end_at == end_at


def test_create_appointment_request_is_immutable():
    request = CreateAppointmentRequest(
        patient_id=uuid4(),
        doctor_id=uuid4(),
        facility_id=uuid4(),
        start_at=datetime(2027, 3, 1, 10, 0, tzinfo=timezone.utc),
        end_at=datetime(2027, 3, 1, 10, 30, tzinfo=timezone.utc),
    )

    with pytest.raises(AttributeError):
        request.patient_id = uuid4()