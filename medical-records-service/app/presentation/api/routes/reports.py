from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, status

from app.application.exceptions.report_exceptions import ApplicationError
from app.application.use_cases.create_report import CreateReportUseCase
from app.application.use_cases.get_report import GetReportUseCase
from app.application.use_cases.list_pending_visits import ListPendingVisitsUseCase
from app.application.use_cases.list_reports import (
    ListDoctorReportsUseCase,
    ListPatientReportsUseCase,
)
from app.auth import CurrentViewer
from app.presentation.api.schemas.report_request import ReportRequest
from app.presentation.api.schemas.report_response import PendingVisitResponse, ReportResponse
from app.presentation.dependencies.use_cases import (
    get_create_report_use_case,
    get_doctor_reports_use_case,
    get_patient_reports_use_case,
    get_pending_visits_use_case,
    get_report_use_case,
)

router = APIRouter(prefix="/api/v1", tags=["Reports"])

PatientReports = Annotated[ListPatientReportsUseCase, Depends(get_patient_reports_use_case)]


@router.post(
    "/reports",
    status_code=status.HTTP_201_CREATED,
    summary="Write the report of a completed consultation (its doctor, once)",
)
def create_report(
    body: ReportRequest,
    viewer: CurrentViewer,
    use_case: Annotated[CreateReportUseCase, Depends(get_create_report_use_case)],
    correlation_id: Annotated[str | None, Header(alias="X-Correlation-ID")] = None,
) -> ReportResponse:
    return ReportResponse.of(use_case.execute(body.to_application(correlation_id), viewer))


@router.get("/reports/me", summary="The signed-in patient's reports")
def my_reports(viewer: CurrentViewer, use_case: PatientReports) -> list[ReportResponse]:
    return [ReportResponse.of(r) for r in use_case.execute(viewer.user_id, viewer)]


@router.get("/reports/pending", summary="The signed-in doctor's completed visits without a report")
def pending_reports(
    viewer: CurrentViewer,
    use_case: Annotated[ListPendingVisitsUseCase, Depends(get_pending_visits_use_case)],
) -> list[PendingVisitResponse]:
    return [PendingVisitResponse.of(v) for v in use_case.execute(viewer)]


@router.get("/reports", summary="Reports written by a doctor (that doctor)")
def doctor_reports(
    viewer: CurrentViewer,
    use_case: Annotated[ListDoctorReportsUseCase, Depends(get_doctor_reports_use_case)],
    doctor_id: Annotated[UUID | None, Query(alias="doctorId")] = None,
) -> list[ReportResponse]:
    if doctor_id is None:
        raise ApplicationError("doctorId is required.")
    return [ReportResponse.of(r) for r in use_case.execute(doctor_id, viewer)]


@router.get("/reports/{report_id}", summary="One report (its patient, its author)")
def get_report(
    report_id: UUID,
    viewer: CurrentViewer,
    use_case: Annotated[GetReportUseCase, Depends(get_report_use_case)],
) -> ReportResponse:
    return ReportResponse.of(use_case.execute(report_id, viewer))


# Before /patients/{patient_id}/reports, which would read "me" as an id.
@router.get("/patients/me/reports", summary="The signed-in patient's report history")
def my_report_history(viewer: CurrentViewer, use_case: PatientReports) -> list[ReportResponse]:
    return my_reports(viewer, use_case)


@router.get("/patients/{patient_id}/reports", summary="A patient's report history (that patient)")
def patient_reports(
    patient_id: UUID, viewer: CurrentViewer, use_case: PatientReports
) -> list[ReportResponse]:
    return [ReportResponse.of(r) for r in use_case.execute(patient_id, viewer)]
