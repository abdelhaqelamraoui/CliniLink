"""Helpers shared by the use cases: loading with access checks, the notice rule."""

from uuid import UUID

from app.application.dto.viewer import Viewer
from app.application.exceptions.appointment_exceptions import (
    AccessDeniedError,
    AppointmentNotFoundError,
    NoticeTooShortError,
)
from app.application.interfaces.unit_of_work import UnitOfWork
from app.application.policy import SchedulingPolicy
from app.domain.entities.appointment import Appointment


def can_see(viewer: Viewer, appointment: Appointment) -> bool:
    return (
        viewer.is_staff
        or viewer.user_id == appointment.patient_id
        or viewer.user_id == appointment.doctor_id
    )


def load(
    uow: UnitOfWork, appointment_id: UUID, viewer: Viewer, *, for_update: bool = False
) -> Appointment:
    """The appointment, if this viewer may see it (404 otherwise, so ids are not
    probed).
    """
    appointment = uow.appointment_repository.get_by_id(
        appointment_id, for_update=for_update
    )
    if appointment is None or not can_see(viewer, appointment):
        raise AppointmentNotFoundError("Appointment not found.")
    return appointment


def require_care_team(viewer: Viewer, appointment: Appointment) -> None:
    """Check-in, no-show and completion: the appointment's doctor, or staff."""
    if not (viewer.is_staff or viewer.user_id == appointment.doctor_id):
        raise AccessDeniedError("Only the doctor or staff can do this.")


def require_notice(
    viewer: Viewer, appointment: Appointment, policy: SchedulingPolicy
) -> None:
    """Patients must cancel or move at least ``min_notice`` before the start; staff
    and the doctor may at any time.
    """
    if viewer.is_staff or viewer.user_id == appointment.doctor_id:
        return
    if appointment.start_at - policy.now() < policy.min_notice:
        hours = policy.min_notice.total_seconds() / 3600
        raise NoticeTooShortError(
            f"Appointments can be changed until {hours:g} hours before they start; "
            "please call the clinic."
        )
