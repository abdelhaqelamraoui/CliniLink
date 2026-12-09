import uuid
from datetime import date, datetime
from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, status
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel
from sqlalchemy.orm import Session

from app import reports
from app.appointments import AppointmentClient
from app.auth import CurrentViewer
from app.config import get_settings
from app.db import get_db
from app.errors import ApiError
from app.models import CompletedVisitModel, ReportModel

router = APIRouter(prefix="/api/v1", tags=["Reports"])
Db = Annotated[Session, Depends(get_db)]


@lru_cache
def appointment_client() -> AppointmentClient:
    return AppointmentClient(get_settings())


Appointments = Annotated[AppointmentClient, Depends(appointment_client)]


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class ReportIn(CamelModel):
    appointment_id: uuid.UUID
    diagnosis: str = Field(min_length=1, max_length=5000, pattern=r"\S")
    prescription: str = Field(default="", max_length=5000)
    notes: str = Field(default="", max_length=10000)


class ReportOut(CamelModel):
    id: uuid.UUID
    appointment_id: uuid.UUID
    patient_id: uuid.UUID
    patient_name: str
    doctor_id: uuid.UUID
    doctor_name: str
    specialty: str
    facility_name: str
    date: date
    diagnosis: str
    prescription: str
    notes: str
    created_at: datetime

    @classmethod
    def of(cls, r: ReportModel) -> ReportOut:
        return cls(
            id=r.id,
            appointment_id=r.appointment_id,
            patient_id=r.patient_id,
            patient_name=r.patient_name,
            doctor_id=r.doctor_id,
            doctor_name=r.doctor_name,
            specialty=r.specialty,
            facility_name=r.facility_name,
            date=r.visit_date,
            diagnosis=r.diagnosis,
            prescription=r.prescription,
            notes=r.notes,
            created_at=r.created_at,
        )


class PendingVisit(CamelModel):
    appointment_id: uuid.UUID
    patient_id: uuid.UUID
    date: date

    @classmethod
    def of(cls, v: CompletedVisitModel) -> PendingVisit:
        return cls(appointment_id=v.appointment_id, patient_id=v.patient_id, date=v.visit_date)


def _out(rows: list[ReportModel]) -> list[ReportOut]:
    return [ReportOut.of(r) for r in rows]


@router.post(
    "/reports",
    status_code=status.HTTP_201_CREATED,
    response_model=ReportOut,
    response_model_by_alias=True,
    summary="Write the report of a completed consultation (its doctor, once)",
)
def create_report(
    body: ReportIn,
    viewer: CurrentViewer,
    db: Db,
    appointments: Appointments,
    correlation_id: Annotated[str | None, Header(alias="X-Correlation-ID")] = None,
) -> ReportOut:
    r = reports.create(
        db,
        appointments,
        viewer,
        body.appointment_id,
        body.diagnosis,
        body.prescription,
        body.notes,
        correlation_id,
    )
    return ReportOut.of(r)


@router.get(
    "/reports/me",
    response_model=list[ReportOut],
    response_model_by_alias=True,
    summary="The signed-in patient's reports",
)
def my_reports(viewer: CurrentViewer, db: Db) -> list[ReportOut]:
    return _out(reports.for_patient(db, viewer, viewer.user_id))


@router.get(
    "/reports/pending",
    response_model=list[PendingVisit],
    response_model_by_alias=True,
    summary="The signed-in doctor's completed visits without a report",
)
def pending_reports(viewer: CurrentViewer, db: Db) -> list[PendingVisit]:
    return [PendingVisit.of(v) for v in reports.pending(db, viewer)]


@router.get(
    "/reports",
    response_model=list[ReportOut],
    response_model_by_alias=True,
    summary="Reports written by a doctor (that doctor, staff)",
)
def doctor_reports(
    viewer: CurrentViewer,
    db: Db,
    doctor_id: Annotated[uuid.UUID | None, Query(alias="doctorId")] = None,
) -> list[ReportOut]:
    if doctor_id is None:
        raise ApiError("doctorId is required.")
    return _out(reports.for_doctor(db, viewer, doctor_id))


@router.get(
    "/reports/{report_id}",
    response_model=ReportOut,
    response_model_by_alias=True,
    summary="One report (its patient, its author, staff)",
)
def get_report(report_id: uuid.UUID, viewer: CurrentViewer, db: Db) -> ReportOut:
    return ReportOut.of(reports.get(db, viewer, report_id))


@router.get(
    "/patients/{patient_id}/reports",
    response_model=list[ReportOut],
    response_model_by_alias=True,
    summary="A patient's report history (that patient, staff)",
)
def patient_reports(patient_id: uuid.UUID, viewer: CurrentViewer, db: Db) -> list[ReportOut]:
    return _out(reports.for_patient(db, viewer, patient_id))
