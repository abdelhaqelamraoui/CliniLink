import json
from datetime import time
from uuid import uuid4

import httpx
import pytest

from app.application.exceptions.doctor_unavailable_error import (
    AvailabilityServiceUnavailableError,
)
from app.application.use_cases.create_appointment import (
    CreateAppointmentRequest,
    CreateAppointmentUseCase,
)
from app.config import Settings
from app.domain.enums.appointment_status import AppointmentStatus as S
from app.infrastructure.external_services.doctor_availability_client import (
    HttpAvailabilityService,
)
from app.infrastructure.messaging.consumer import Outcome, process
from app.infrastructure.persistence.appointment_repository_impl import (
    SqlAlchemyAppointmentRepository,
)
from tests.conftest import DOCTOR, FACILITY, MONDAY, PATIENT, at


def absence(
    event_id=None, doctor=DOCTOR, start="2030-01-07", end="2030-01-07"
) -> bytes:
    return json.dumps(
        {
            "event_id": str(event_id or uuid4()),
            "event_type": "DoctorAbsenceRecorded",
            "event_version": 1,
            "aggregate_id": str(uuid4()),
            "aggregate_version": 1,
            "occurred_at": "2030-01-01T00:00:00Z",
            "correlation_id": "c-1",
            "producer": "doctor-availability-service",
            "payload": {
                "absence_id": str(uuid4()),
                "doctor_id": str(doctor),
                "from_date": start,
                "to_date": end,
                "reason": "Conference",
            },
        }
    ).encode()


def test_consumer_cancels_and_deduplicates(db, uow, availability, policy, monkeypatch):
    monkeypatch.setattr(
        "app.infrastructure.messaging.consumer.get_settings",
        lambda: type("S", (), {"policy": lambda self: policy})(),
    )
    a = CreateAppointmentUseCase(uow, availability, policy).execute(
        CreateAppointmentRequest(PATIENT, "Amine", DOCTOR, at(10))
    )
    event_id = uuid4()
    assert process(absence(event_id), "doctor.absence_recorded") is Outcome.ACK
    assert process(absence(event_id), "doctor.absence_recorded") is Outcome.ACK  # no-op
    with db() as s:
        assert (
            SqlAlchemyAppointmentRepository(s).get_by_id(a.id).status
            == S.CANCELLED_DOCTOR_ABSENT
        )


def test_consumer_rejects_bad_messages(db):
    assert process(b"{}", "doctor.absence_recorded") is Outcome.REJECT
    assert (
        process(
            absence(start="2030-01-08", end="2030-01-07"), "doctor.absence_recorded"
        )
        is Outcome.REJECT
    )
    assert process(absence(), "doctor.rated") is Outcome.IGNORED


def test_times_survive_the_database_in_utc(db, uow, availability, policy):
    a = CreateAppointmentUseCase(uow, availability, policy).execute(
        CreateAppointmentRequest(PATIENT, "Amine", DOCTOR, at(10))
    )
    with db() as s:
        stored = SqlAlchemyAppointmentRepository(s).get_by_id(a.id)
    assert stored.start_at == at(10) and stored.facility_id == FACILITY


def settings() -> Settings:
    return Settings(
        doctor_availability_url="http://ms2",
        keycloak_token_url="http://kc/token",
        APPOINTMENT_KC_CLIENT_SECRET="s3cret",
    )


def transport(slot_status=200, slot_body=None, token_calls=None):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/token":
            if token_calls is not None:
                token_calls.append(request.content)
            return httpx.Response(200, json={"access_token": "t", "expires_in": 300})
        assert request.headers["Authorization"] == "Bearer t"
        assert request.url.params["start"] == "10:00"
        return httpx.Response(slot_status, json=slot_body or {})

    return httpx.MockTransport(handler)


BOOKABLE = {
    "bookable": True,
    "reason": None,
    "end_time": "10:30",
    "facility_id": str(FACILITY),
    "price": 50.0,
    "currency": "EUR",
    "doctor_first_name": "Daniel",
    "doctor_last_name": "Lefevre",
    "specialty": "cardiology",
    "facility_name": "Clinique Pau Centre",
}


def test_http_client_maps_the_slot_check():
    calls: list = []
    client = HttpAvailabilityService(
        settings(),
        httpx.Client(transport=transport(slot_body=BOOKABLE, token_calls=calls)),
    )
    r = client.check_availability(DOCTOR, MONDAY, time(10))
    assert (r.is_available, r.end_time, r.doctor_name, r.consultation_price.amount) == (
        True,
        time(10, 30),
        "Dr Daniel Lefevre",
        50,
    )
    client.check_availability(DOCTOR, MONDAY, time(10))
    assert len(calls) == 1  # token reused
    assert b"client_credentials" in calls[0]


def test_http_client_refusals_and_failures():
    refused = HttpAvailabilityService(
        settings(),
        httpx.Client(
            transport=transport(
                slot_body={"bookable": False, "reason": "DOCTOR_ABSENT"}
            )
        ),
    )
    assert (
        refused.check_availability(DOCTOR, MONDAY, time(10)).reason == "DOCTOR_ABSENT"
    )
    missing = HttpAvailabilityService(
        settings(), httpx.Client(transport=transport(404))
    )
    assert (
        missing.check_availability(DOCTOR, MONDAY, time(10)).reason
        == "DOCTOR_NOT_FOUND"
    )
    broken = HttpAvailabilityService(settings(), httpx.Client(transport=transport(500)))
    with pytest.raises(AvailabilityServiceUnavailableError):
        broken.check_availability(DOCTOR, MONDAY, time(10))
