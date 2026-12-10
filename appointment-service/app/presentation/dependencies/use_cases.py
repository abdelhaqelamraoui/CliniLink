from fastapi import Depends

from app.application.interfaces.availability_service import (
    AvailabilityService,
)
from app.application.interfaces.unit_of_work import UnitOfWork
from app.application.use_cases.cancel_appointment import (
    CancelAppointmentUseCase,
)
from app.application.use_cases.check_in_appointment import (
    CheckInAppointmentUseCase,
)
from app.application.use_cases.complete_appointment import (
    CompleteAppointmentUseCase,
)
from app.application.use_cases.create_appointment import (
    CreateAppointmentUseCase,
)
from app.application.use_cases.expire_appointments import (
    ExpireAppointmentsUseCase,
)
from app.application.use_cases.get_appointment import (
    GetAppointmentUseCase,
)
from app.application.use_cases.get_doctor_appointment_conflicts import (
    GetDoctorAppointmentConflictsUseCase,
)
from app.application.use_cases.get_doctor_daily_appointments import (
    GetDoctorDailyAppointmentsUseCase,
)
from app.application.use_cases.get_patient_appointments import (
    GetPatientAppointmentsUseCase,
)
from app.application.use_cases.process_availability_change import (
    ProcessAvailabilityChangeUseCase,
)
from app.application.use_cases.reschedule_appointment import (
    RescheduleAppointmentUseCase,
)
from app.application.use_cases.verify_appointment_completion import (
    VerifyAppointmentCompletionUseCase,
)
from app.domain.repositories.appointment_repository import (
    AppointmentRepository,
)
from app.presentation.dependencies.appointment_repository import (
    get_appointment_repository,
)
from app.presentation.dependencies.availability_service import (
    get_availability_service,
)
from app.presentation.dependencies.correlation_id import (
    get_correlation_id,
)
from app.presentation.dependencies.unit_of_work import (
    get_unit_of_work,
)


def get_create_appointment_use_case(
    unit_of_work: UnitOfWork = Depends(get_unit_of_work),
    availability_service: AvailabilityService = Depends(
        get_availability_service
    ),
    correlation_id: str = Depends(get_correlation_id),
) -> CreateAppointmentUseCase:
    """Provide the appointment creation use case."""

    return CreateAppointmentUseCase(
        unit_of_work,
        availability_service,
        correlation_id,
    )


def get_cancel_appointment_use_case(
    unit_of_work: UnitOfWork = Depends(get_unit_of_work),
    correlation_id: str = Depends(get_correlation_id),
) -> CancelAppointmentUseCase:
    """Provide the appointment cancellation use case."""

    return CancelAppointmentUseCase(unit_of_work, correlation_id)


def get_reschedule_appointment_use_case(
    unit_of_work: UnitOfWork = Depends(get_unit_of_work),
    availability_service: AvailabilityService = Depends(
        get_availability_service
    ),
    correlation_id: str = Depends(get_correlation_id),
) -> RescheduleAppointmentUseCase:
    """Provide the appointment rescheduling use case."""

    return RescheduleAppointmentUseCase(
        unit_of_work,
        availability_service,
        correlation_id,
    )


def get_complete_appointment_use_case(
    unit_of_work: UnitOfWork = Depends(get_unit_of_work),
    correlation_id: str = Depends(get_correlation_id),
) -> CompleteAppointmentUseCase:
    """Provide the appointment completion use case."""

    return CompleteAppointmentUseCase(unit_of_work, correlation_id)


def get_check_in_appointment_use_case(
    unit_of_work: UnitOfWork = Depends(get_unit_of_work),
) -> CheckInAppointmentUseCase:
    """Provide the appointment check-in use case."""

    return CheckInAppointmentUseCase(unit_of_work)


def get_expire_appointments_use_case(
    unit_of_work: UnitOfWork = Depends(get_unit_of_work),
) -> ExpireAppointmentsUseCase:
    """Provide the appointment expiration use case."""

    return ExpireAppointmentsUseCase(unit_of_work)


def get_process_availability_change_use_case(
    unit_of_work: UnitOfWork = Depends(get_unit_of_work),
    correlation_id: str = Depends(get_correlation_id),
) -> ProcessAvailabilityChangeUseCase:
    """Provide the affected-period availability change use case."""

    return ProcessAvailabilityChangeUseCase(
        unit_of_work,
        correlation_id,
    )


def get_appointment_use_case(
    repository: AppointmentRepository = Depends(
        get_appointment_repository
    ),
) -> GetAppointmentUseCase:
    """Provide the single appointment retrieval use case."""

    return GetAppointmentUseCase(repository)


def get_patient_appointments_use_case(
    repository: AppointmentRepository = Depends(
        get_appointment_repository
    ),
) -> GetPatientAppointmentsUseCase:
    """Provide the patient appointments retrieval use case."""

    return GetPatientAppointmentsUseCase(repository)


def get_doctor_daily_appointments_use_case(
    repository: AppointmentRepository = Depends(
        get_appointment_repository
    ),
) -> GetDoctorDailyAppointmentsUseCase:
    """Provide the doctor daily appointments retrieval use case."""

    return GetDoctorDailyAppointmentsUseCase(repository)


def get_doctor_appointment_conflicts_use_case(
    repository: AppointmentRepository = Depends(
        get_appointment_repository
    ),
) -> GetDoctorAppointmentConflictsUseCase:
    """Provide the doctor appointment conflict-checking use case."""

    return GetDoctorAppointmentConflictsUseCase(repository)


def get_verify_appointment_completion_use_case(
    repository: AppointmentRepository = Depends(
        get_appointment_repository
    ),
) -> VerifyAppointmentCompletionUseCase:
    """Provide the appointment completion verification use case."""

    return VerifyAppointmentCompletionUseCase(repository)