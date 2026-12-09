from app.application.dto.get_doctor_appointment_conflicts_request import (
    GetDoctorAppointmentConflictsRequest,
)
from app.domain.repositories.appointment_repository import (
    AppointmentRepository,
)


class GetDoctorAppointmentConflictsUseCase:
    """Check whether a doctor has reserved appointments in a given period."""

    def __init__(
        self,
        appointment_repository: AppointmentRepository,
    ) -> None:
        self.appointment_repository = appointment_repository

    def execute(
        self,
        request: GetDoctorAppointmentConflictsRequest,
    ) -> bool:
        """Return whether any reserved appointment overlaps the period."""

        appointments = (
            self.appointment_repository.find_reserved_overlapping_period(
                doctor_id=request.doctor_id,
                start_at=request.start_at,
                end_at=request.end_at,
            )
        )

        return bool(appointments)