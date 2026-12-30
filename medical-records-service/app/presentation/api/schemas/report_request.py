from typing import Annotated
from uuid import UUID

from pydantic import Field, StrictBool, StringConstraints

from app.application.use_cases.create_report import CreateReportRequest
from app.domain.entities.medical_report import MedicalReport
from app.presentation.api.schemas.base import CamelModel

# Trimmed first, so the limits count what is stored.
Diagnosis = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=MedicalReport.DIAGNOSIS_MIN,
        max_length=MedicalReport.DIAGNOSIS_MAX,
    ),
]
Prescription = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=MedicalReport.PRESCRIPTION_MAX)
]
DoctorNotes = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=MedicalReport.DOCTOR_NOTES_MAX)
]


class ReportRequest(CamelModel):
    appointment_id: UUID
    diagnosis: Diagnosis
    prescription: Prescription = ""
    notes: str = Field(default="", max_length=10000, description="Shown to the patient.")
    doctor_notes: DoctorNotes | None = Field(
        default=None, description="Only the report's author can read them."
    )
    follow_up_recommended: StrictBool | None = Field(
        default=None, description="Null or absent: not stated."
    )

    def to_application(self, correlation_id: str | None) -> CreateReportRequest:
        return CreateReportRequest(**self.model_dump(by_alias=False), correlation_id=correlation_id)
