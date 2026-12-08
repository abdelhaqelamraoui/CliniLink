"""Route table: which internal service handles each public path under /api/v1.

Paths here are relative to /api/v1 (e.g. "/doctors/42/availability"). The first matching rule
wins, so more specific paths come before the general ones of the same resource.
"""

from __future__ import annotations

import re
from enum import StrEnum

from app.config import Settings

API_PREFIX = "/api/v1"


class Service(StrEnum):
    USER_AUTH = "user-auth-service"  # MS1
    DOCTOR_AVAILABILITY = "doctor-availability-service"  # MS2
    APPOINTMENT = "appointment-service"  # MS3
    QUEUE_RESOURCE = "queue-resource-service"  # MS4
    MEDICAL_RECORDS = "medical-records-service"  # MS5
    FEEDBACK = "feedback-service"  # MS6
    NOTIFICATION = "notification-service"  # MS7


_ID = r"[^/]+"


def _prefix(pattern: str) -> re.Pattern[str]:
    """The path itself or anything below it, e.g. /appointments and /appointments/42/cancel."""
    return re.compile(rf"{pattern}(?:/.*)?")


_ROUTES: tuple[tuple[re.Pattern[str], Service], ...] = (
    # MS1 User and Authentication
    (_prefix("/auth"), Service.USER_AUTH),
    (_prefix("/users"), Service.USER_AUTH),
    (_prefix("/admin/users"), Service.USER_AUTH),
    (_prefix("/admin/staff"), Service.USER_AUTH),
    # MS7 Notification (admin side)
    (_prefix("/admin/notifications"), Service.NOTIFICATION),
    # Sub-resources of a doctor owned by other services
    (_prefix(rf"/doctors/{_ID}/appointments"), Service.APPOINTMENT),
    (_prefix(rf"/doctors/{_ID}/ratings"), Service.FEEDBACK),
    # MS2 Doctor, Facility and Availability
    (_prefix("/doctors"), Service.DOCTOR_AVAILABILITY),
    (_prefix("/facilities"), Service.DOCTOR_AVAILABILITY),
    # MS3 Appointment Management
    (_prefix(rf"/patients/{_ID}/appointments"), Service.APPOINTMENT),
    (_prefix("/appointments"), Service.APPOINTMENT),
    # MS5 Medical Records
    (_prefix(rf"/patients/{_ID}/reports"), Service.MEDICAL_RECORDS),
    (_prefix("/reports"), Service.MEDICAL_RECORDS),
    # MS4 Queue and Resource Management (REST and live-queue WebSockets)
    (_prefix("/queues"), Service.QUEUE_RESOURCE),
    (_prefix("/resources"), Service.QUEUE_RESOURCE),
    (_prefix("/ws/queues"), Service.QUEUE_RESOURCE),
    # MS6 Feedback and Ratings
    (_prefix("/ratings"), Service.FEEDBACK),
    (_prefix("/feedback"), Service.FEEDBACK),
    # MS7 Notification
    (_prefix("/notifications"), Service.NOTIFICATION),
)


def is_safe_path(path: str) -> bool:
    """Rejects dot segments and empty segments, so a path cannot escape the matched route."""
    segments = path.split("/")[1:]
    return path.startswith("/") and all(segment not in ("", ".", "..") for segment in segments)


def resolve_service(path: str) -> Service | None:
    if not is_safe_path(path):
        return None
    for pattern, service in _ROUTES:
        if pattern.fullmatch(path):
            return service
    return None


def service_base_url(settings: Settings, service: Service) -> str:
    urls = {
        Service.USER_AUTH: settings.user_auth_service_url,
        Service.DOCTOR_AVAILABILITY: settings.doctor_availability_service_url,
        Service.APPOINTMENT: settings.appointment_service_url,
        Service.QUEUE_RESOURCE: settings.queue_resource_service_url,
        Service.MEDICAL_RECORDS: settings.medical_records_service_url,
        Service.FEEDBACK: settings.feedback_service_url,
        Service.NOTIFICATION: settings.notification_service_url,
    }
    return urls[service].rstrip("/")
