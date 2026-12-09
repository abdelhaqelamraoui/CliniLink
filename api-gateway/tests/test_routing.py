import pytest

from app.auth import is_public
from app.proxy import upstream_url
from app.routing import Service, resolve_service
from tests.conftest import make_settings


@pytest.mark.parametrize(
    ("path", "service"),
    [
        ("/auth/register", Service.USER_AUTH),
        ("/users/me", Service.USER_AUTH),
        ("/admin/users", Service.USER_AUTH),
        ("/admin/staff/42", Service.USER_AUTH),
        ("/doctors", Service.DOCTOR_AVAILABILITY),
        ("/doctors/42", Service.DOCTOR_AVAILABILITY),
        ("/doctors/42/availability", Service.DOCTOR_AVAILABILITY),
        ("/doctors/me/availability", Service.DOCTOR_AVAILABILITY),
        ("/doctors/me/price", Service.DOCTOR_AVAILABILITY),
        ("/doctors/42/absences", Service.DOCTOR_AVAILABILITY),
        ("/facilities", Service.DOCTOR_AVAILABILITY),
        ("/doctors/42/ratings", Service.FEEDBACK),
        ("/ratings", Service.FEEDBACK),
        ("/appointments", Service.APPOINTMENT),
        ("/appointments/42/reschedule", Service.APPOINTMENT),
        ("/appointments/requests/key-1", Service.APPOINTMENT),
        ("/patients/me/appointments", Service.APPOINTMENT),
        ("/doctors/me/appointments", Service.APPOINTMENT),
        ("/queues/doctors/42", Service.QUEUE_RESOURCE),
        ("/queues/resources/42", Service.QUEUE_RESOURCE),
        ("/ws/queues/doctors/42", Service.QUEUE_RESOURCE),
        ("/reports", Service.MEDICAL_RECORDS),
        ("/reports/42", Service.MEDICAL_RECORDS),
        ("/patients/me/reports", Service.MEDICAL_RECORDS),
        ("/notifications", Service.NOTIFICATION),
        ("/notifications/me", Service.NOTIFICATION),
        ("/admin/notifications/dlq", Service.NOTIFICATION),
    ],
)
def test_each_public_path_reaches_its_service(path: str, service: Service) -> None:
    assert resolve_service(path) == service


@pytest.mark.parametrize(
    "path",
    [
        "/",
        "/unknown",
        "/doctorsx",
        "/admin/doctors",
        "/patients/me",
        "/doctors/../users/me",
        "/doctors/./42",
        "/doctors//42",
        "/doctors/42/",
    ],
)
def test_unknown_or_unsafe_paths_have_no_route(path: str) -> None:
    assert resolve_service(path) is None


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/auth/login"),
        ("GET", "/auth/register"),
        ("POST", "/auth/register"),
        ("GET", "/doctors"),
        ("HEAD", "/doctors"),
        ("GET", "/doctors/42"),
        ("GET", "/doctors/42/availability"),
        ("GET", "/doctors/42/slots"),
        ("GET", "/doctors/42/ratings"),
        ("GET", "/facilities"),
        ("GET", "/facilities/7"),
        ("GET", "/resources"),
        ("GET", "/resources/7"),
    ],
)
def test_public_routes(method: str, path: str) -> None:
    assert is_public(method, path)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/auth/logout"),
        ("GET", "/users/me"),
        ("GET", "/doctors/me"),
        ("GET", "/doctors/me/appointments"),
        ("PUT", "/doctors/me/availability"),
        ("PUT", "/doctors/me/price"),
        ("POST", "/doctors/42/absences"),
        ("POST", "/doctors"),
        ("POST", "/resources"),
        ("PATCH", "/resources/7"),
        ("DELETE", "/resources/7"),
        ("GET", "/doctors/42/appointments"),
        ("GET", "/appointments/42"),
        ("POST", "/appointments"),
        ("GET", "/queues/doctors/42"),
        ("GET", "/reports/42"),
        ("GET", "/notifications/me"),
        ("GET", "/admin/users"),
    ],
)
def test_protected_routes(method: str, path: str) -> None:
    assert not is_public(method, path)


def test_public_websocket_routes() -> None:
    assert is_public("GET", "/ws/queues/doctors/42", websocket=True)
    assert is_public("GET", "/ws/queues/resources/42", websocket=True)
    assert not is_public("GET", "/ws/queues/me", websocket=True)
    assert not is_public("GET", "/doctors", websocket=True)


def test_upstream_url_appends_the_path_and_keeps_the_query() -> None:
    settings = make_settings(
        doctor_availability_service_url="http://doctor-availability-service:8000/api/v1/",
        notification_service_url="http://notification-service:8007",
    )
    url = upstream_url(
        settings, Service.DOCTOR_AVAILABILITY, "/doctors", "specialty=cardiology&page=2"
    )
    assert str(url) == (
        "http://doctor-availability-service:8000/api/v1/doctors?specialty=cardiology&page=2"
    )
    url = upstream_url(settings, Service.NOTIFICATION, "/notifications/me", "")
    assert str(url) == "http://notification-service:8007/notifications/me"
