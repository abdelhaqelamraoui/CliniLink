from app.application.exceptions.appointment_exceptions import ApplicationError


class DoctorUnavailableError(ApplicationError):
    """doctor-availability-service says the slot is not in the doctor's schedule.

    ``reason``: DOCTOR_INACTIVE, OUTSIDE_WORKING_HOURS, DOCTOR_ABSENT, IN_THE_PAST, or
    DOCTOR_NOT_FOUND."""

    status_code = 409
    code = "SLOT_UNAVAILABLE"


class AvailabilityServiceUnavailableError(ApplicationError):
    """doctor-availability-service could not be reached: nothing was booked."""

    status_code = 503
    code = "AVAILABILITY_UNAVAILABLE"
