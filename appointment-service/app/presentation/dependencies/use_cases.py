from typing import Annotated

from fastapi import Depends

from app.application.interfaces.availability_service import AvailabilityService
from app.application.interfaces.unit_of_work import UnitOfWork
from app.application.policy import SchedulingPolicy
from app.application.use_cases.cancel_appointment import CancelAppointmentUseCase
from app.application.use_cases.complete_appointment import (
    CheckInAppointmentUseCase,
    CompleteAppointmentUseCase,
    MarkNoShowUseCase,
)
from app.application.use_cases.create_appointment import CreateAppointmentUseCase
from app.application.use_cases.get_appointment import (
    FindBookingUseCase,
    GetAppointmentUseCase,
)
from app.application.use_cases.get_daily_stats import GetDailyStatsUseCase
from app.application.use_cases.get_doctor_daily_appointments import (
    GetDoctorDailyAppointmentsUseCase,
)
from app.application.use_cases.get_patient_appointments import (
    GetPatientAppointmentsUseCase,
)
from app.application.use_cases.reschedule_appointment import (
    RescheduleAppointmentUseCase,
)
from app.config import get_settings
from app.presentation.dependencies.availability_service import get_availability_service
from app.presentation.dependencies.unit_of_work import get_unit_of_work

UoW = Annotated[UnitOfWork, Depends(get_unit_of_work)]
Availability = Annotated[AvailabilityService, Depends(get_availability_service)]


def get_policy() -> SchedulingPolicy:
    return get_settings().policy()


Policy = Annotated[SchedulingPolicy, Depends(get_policy)]


def get_create_appointment_use_case(
    uow: UoW, availability: Availability, policy: Policy
) -> CreateAppointmentUseCase:
    return CreateAppointmentUseCase(uow, availability, policy)


def get_reschedule_appointment_use_case(
    uow: UoW, availability: Availability, policy: Policy
) -> RescheduleAppointmentUseCase:
    return RescheduleAppointmentUseCase(uow, availability, policy)


def get_cancel_appointment_use_case(
    uow: UoW, policy: Policy
) -> CancelAppointmentUseCase:
    return CancelAppointmentUseCase(uow, policy)


def get_check_in_use_case(uow: UoW, policy: Policy) -> CheckInAppointmentUseCase:
    return CheckInAppointmentUseCase(uow, policy)


def get_no_show_use_case(uow: UoW, policy: Policy) -> MarkNoShowUseCase:
    return MarkNoShowUseCase(uow, policy)


def get_complete_appointment_use_case(
    uow: UoW, policy: Policy
) -> CompleteAppointmentUseCase:
    return CompleteAppointmentUseCase(uow, policy)


def get_appointment_use_case(uow: UoW) -> GetAppointmentUseCase:
    return GetAppointmentUseCase(uow)


def get_find_booking_use_case(uow: UoW) -> FindBookingUseCase:
    return FindBookingUseCase(uow)


def get_patient_appointments_use_case(uow: UoW) -> GetPatientAppointmentsUseCase:
    return GetPatientAppointmentsUseCase(uow)


def get_doctor_daily_appointments_use_case(
    uow: UoW, policy: Policy
) -> GetDoctorDailyAppointmentsUseCase:
    return GetDoctorDailyAppointmentsUseCase(uow, policy)


def get_daily_stats_use_case(uow: UoW, policy: Policy) -> GetDailyStatsUseCase:
    return GetDailyStatsUseCase(uow, policy)
