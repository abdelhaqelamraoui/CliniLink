from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.domain.entities.doctor import Doctor
from app.domain.value_objects.money import Money
from app.presentation.api.doctor_routes import (
    get_availability_service,
    get_doctor_service,
    router,
)
from app.presentation.api.error_handlers import register_error_handlers


class FakeDoctorService:
    def __init__(self):
        self.doctors = []
        self.total_records = 0
        self.search_call = None
        self.doctor = None

    def get_doctor(self, doctor_id):
        if self.doctor is None or self.doctor.id != doctor_id:
            raise LookupError("doctor not found")
        return self.doctor

    def search_paginated(self, criteria, page, limit):
        self.search_call = (criteria, page, limit)
        return self.doctors, self.total_records



class FakeAvailabilityService:
    def __init__(self):
        self.slots = []
        self.call = None

    def get_available_slots(self, doctor_id, start_date, end_date):
        self.call = (doctor_id, start_date, end_date)
        return self.slots


def create_doctor():
    return Doctor(
        id=uuid4(),
        user_id=uuid4(),
        facility_id=uuid4(),
        name="Dr. Jane Smith",
        specialty="Cardiology",
        consultation_price=Money(Decimal("75.00")),
        average_rating=4.8,
        rating_count=25,
    )


def create_test_client():
    app = FastAPI()
    app.include_router(router)
    register_error_handlers(app)

    service = FakeDoctorService()
    availability_service = FakeAvailabilityService()

    app.dependency_overrides[get_doctor_service] = lambda: service
    app.dependency_overrides[get_availability_service] = (
        lambda: availability_service
    )

    service.availability_service = availability_service

    return TestClient(app), service


def test_search_doctors_returns_paginated_results():
    client, service = create_test_client()
    doctor = create_doctor()
    service.doctors = [doctor]
    service.total_records = 1

    response = client.get("/api/v1/doctors")

    assert response.status_code == 200
    body = response.json()

    assert len(body["data"]) == 1
    assert body["data"][0]["id"] == str(doctor.id)
    assert body["data"][0]["facility_id"] == str(doctor.facility_id)
    assert body["data"][0]["name"] == "Dr. Jane Smith"
    assert body["data"][0]["specialty"] == "Cardiology"
    assert body["data"][0]["consultation_price"] == {
        "amount": "75.00",
        "currency": "EUR",
    }
    assert body["data"][0]["average_rating"] == 4.8
    assert body["data"][0]["rating_count"] == 25
    assert body["pagination"] == {
        "page": 1,
        "limit": 20,
        "total_records": 1,
        "total_pages": 1,
    }


def test_search_doctors_passes_filters_and_pagination():
    client, service = create_test_client()

    response = client.get(
        "/api/v1/doctors",
        params={
            "name": "Jane",
            "specialty": "Cardiology",
            "min_price": "50",
            "max_price": "100",
            "min_rating": "4.5",
            "page": "2",
            "limit": "10",
        },
    )

    assert response.status_code == 200

    criteria, page, limit = service.search_call

    assert criteria.name == "Jane"
    assert criteria.specialty == "Cardiology"
    assert criteria.min_price.amount == Decimal("50")
    assert criteria.max_price.amount == Decimal("100")
    assert criteria.min_rating == 4.5
    assert page == 2
    assert limit == 10


def test_search_doctors_returns_zero_pages_when_no_results():
    client, service = create_test_client()
    service.total_records = 0

    response = client.get("/api/v1/doctors")

    assert response.status_code == 200
    assert response.json()["data"] == []
    assert response.json()["pagination"]["total_pages"] == 0


def test_search_doctors_rejects_invalid_price_range():
    client, _ = create_test_client()

    response = client.get(
        "/api/v1/doctors",
        params={"min_price": "100", "max_price": "50"},
    )

    assert response.status_code == 400
    assert response.json()["code"] == "INVALID_PRICE_RANGE"


def test_search_doctors_rejects_location_filter():
    client, service = create_test_client()

    response = client.get(
        "/api/v1/doctors",
        params={"location": "Beirut"},
    )

    assert response.status_code == 501
    assert response.json()["code"] == "LOCATION_SEARCH_NOT_IMPLEMENTED"
    assert service.search_call is None


def test_search_doctors_rejects_invalid_pagination():
    client, _ = create_test_client()

    response = client.get(
        "/api/v1/doctors",
        params={"page": "0", "limit": "101"},
    )

    assert response.status_code == 400
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["code"] == "VALIDATION_FAILED"
    assert response.json()["instance"] == "/api/v1/doctors"


def test_get_doctor_returns_public_profile_details():
    client, service = create_test_client()
    doctor = create_doctor()
    service.doctor = doctor

    response = client.get(f"/api/v1/doctors/{doctor.id}")

    assert response.status_code == 200
    assert response.json() == {
        "id": str(doctor.id),
        "facility_id": str(doctor.facility_id),
        "name": "Dr. Jane Smith",
        "specialty": "Cardiology",
        "consultation_price": {
            "amount": "75.00",
            "currency": "EUR",
        },
        "average_rating": 4.8,
        "rating_count": 25,
    }


def test_get_doctor_returns_404_when_profile_does_not_exist():
    client, _ = create_test_client()
    missing_id = uuid4()

    response = client.get(f"/api/v1/doctors/{missing_id}")

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["code"] == "DOCTOR_NOT_FOUND"
    assert response.json()["instance"] == f"/api/v1/doctors/{missing_id}"


def test_get_doctor_availability_returns_available_slots():
    client, service = create_test_client()
    doctor = create_doctor()
    service.doctor = doctor

    start_at = datetime(2027, 1, 4, 9, 0, tzinfo=UTC)
    end_at = datetime(2027, 1, 4, 9, 30, tzinfo=UTC)
    service.availability_service.slots = [(start_at, end_at)]

    response = client.get(
        f"/api/v1/doctors/{doctor.id}/availability",
        params={"start_date": "2027-01-04", "end_date": "2027-01-04"},
    )

    assert response.status_code == 200
    body = response.json()

    assert body["doctor_id"] == str(doctor.id)
    assert len(body["slots"]) == 1
    assert datetime.fromisoformat(body["slots"][0]["start_at"]) == start_at
    assert datetime.fromisoformat(body["slots"][0]["end_at"]) == end_at
    assert service.availability_service.call == (
        doctor.id,
        datetime(2027, 1, 4).date(),
        datetime(2027, 1, 4).date(),
    )


def test_get_doctor_availability_returns_404_for_unknown_doctor():
    client, _ = create_test_client()
    missing_id = uuid4()

    response = client.get(
        f"/api/v1/doctors/{missing_id}/availability",
        params={"start_date": "2027-01-04", "end_date": "2027-01-04"},
    )

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["code"] == "DOCTOR_NOT_FOUND"


def test_get_doctor_availability_rejects_reversed_date_range():
    client, service = create_test_client()
    doctor = create_doctor()
    service.doctor = doctor

    response = client.get(
        f"/api/v1/doctors/{doctor.id}/availability",
        params={"start_date": "2027-01-05", "end_date": "2027-01-04"},
    )

    assert response.status_code == 400
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["code"] == "INVALID_DATE_RANGE"
    assert service.availability_service.call is None


def test_get_doctor_availability_returns_empty_slots_when_none_available():
    client, service = create_test_client()
    doctor = create_doctor()
    service.doctor = doctor

    response = client.get(
        f"/api/v1/doctors/{doctor.id}/availability",
        params={"start_date": "2027-01-04", "end_date": "2027-01-04"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "doctor_id": str(doctor.id),
        "slots": [],
    }
