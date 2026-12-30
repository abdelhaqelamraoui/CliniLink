from datetime import date, datetime
from uuid import UUID

from app.domain.entities.completed_visit import CompletedVisit
from app.domain.entities.medical_report import MedicalReport
from app.presentation.api.schemas.base import CamelModel


class ReportResponse(CamelModel):
    id: UUID
    appointment_id: UUID
    patient_id: UUID
    patient_name: str
    doctor_id: UUID
    doctor_name: str
    specialty: str
    facility_name: str
    date: date
    diagnosis: str
    prescription: str
    notes: str
    created_at: datetime
    follow_up_recommended: bool | None  # null: not stated
    doctor_notes: str | None  # null for everybody but the author

    @classmethod
    def of(cls, r: MedicalReport) -> ReportResponse:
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
            follow_up_recommended=r.follow_up_recommended,
            doctor_notes=r.doctor_notes,
        )


class PendingVisitResponse(CamelModel):
    appointment_id: UUID
    patient_id: UUID
    date: date

    @classmethod
    def of(cls, v: CompletedVisit) -> PendingVisitResponse:
        return cls(appointment_id=v.appointment_id, patient_id=v.patient_id, date=v.visit_date)
