from typing import Annotated

from fastapi import Depends

from app.application.interfaces.appointment_service import AppointmentService
from app.application.interfaces.unit_of_work import UnitOfWork
from app.application.use_cases.create_report import CreateReportUseCase
from app.application.use_cases.get_report import GetReportUseCase
from app.application.use_cases.list_pending_visits import ListPendingVisitsUseCase
from app.application.use_cases.list_reports import (
    ListDoctorReportsUseCase,
    ListPatientReportsUseCase,
)
from app.presentation.dependencies.appointment_service import get_appointment_service
from app.presentation.dependencies.unit_of_work import get_unit_of_work

UoW = Annotated[UnitOfWork, Depends(get_unit_of_work)]
Appointments = Annotated[AppointmentService, Depends(get_appointment_service)]


def get_create_report_use_case(uow: UoW, appointments: Appointments) -> CreateReportUseCase:
    return CreateReportUseCase(uow, appointments)


def get_report_use_case(uow: UoW) -> GetReportUseCase:
    return GetReportUseCase(uow)


def get_patient_reports_use_case(uow: UoW) -> ListPatientReportsUseCase:
    return ListPatientReportsUseCase(uow)


def get_doctor_reports_use_case(uow: UoW) -> ListDoctorReportsUseCase:
    return ListDoctorReportsUseCase(uow)


def get_pending_visits_use_case(uow: UoW) -> ListPendingVisitsUseCase:
    return ListPendingVisitsUseCase(uow)
