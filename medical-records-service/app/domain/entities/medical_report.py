from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from typing import ClassVar
from uuid import UUID, uuid4

from app.domain.exceptions.report_exceptions import InvalidReportError, VisitNotCompletedError
from app.domain.value_objects.visit import Visit


@dataclass(slots=True)
class MedicalReport:
    """The report of one completed consultation, written by its doctor (FR11, FR17). The
    names are copies taken from appointment-service when it is written.

    ``write`` creates a new report and applies the rules; the constructor only rebuilds a
    stored one, so older reports stay readable when the rules change."""

    id: UUID
    appointment_id: UUID
    patient_id: UUID
    doctor_id: UUID
    patient_name: str
    doctor_name: str
    specialty: str
    facility_name: str
    visit_date: date
    diagnosis: str
    prescription: str
    notes: str
    created_at: datetime
    follow_up_recommended: bool | None = None  # None: not stated
    doctor_notes: str | None = None

    # Limits of a new report (architecture document, Table 23).
    DIAGNOSIS_MIN: ClassVar[int] = 5
    DIAGNOSIS_MAX: ClassVar[int] = 1000
    PRESCRIPTION_MAX: ClassVar[int] = 2000
    DOCTOR_NOTES_MAX: ClassVar[int] = 3000

    @classmethod
    def write(
        cls,
        visit: Visit,
        *,
        diagnosis: str,
        prescription: str = "",
        notes: str = "",
        follow_up_recommended: bool | None = None,
        doctor_notes: str | None = None,
    ) -> MedicalReport:
        if not visit.is_completed:
            raise VisitNotCompletedError("A report is written once the visit is completed.")
        diagnosis, prescription = diagnosis.strip(), prescription.strip()
        doctor_notes = (doctor_notes or "").strip() or None
        if not cls.DIAGNOSIS_MIN <= len(diagnosis) <= cls.DIAGNOSIS_MAX:
            raise InvalidReportError(
                f"The diagnosis must have {cls.DIAGNOSIS_MIN} to {cls.DIAGNOSIS_MAX} characters."
            )
        if len(prescription) > cls.PRESCRIPTION_MAX:
            raise InvalidReportError(
                f"The prescription can have at most {cls.PRESCRIPTION_MAX} characters."
            )
        if len(doctor_notes or "") > cls.DOCTOR_NOTES_MAX:
            raise InvalidReportError(
                f"The doctor's notes can have at most {cls.DOCTOR_NOTES_MAX} characters."
            )
        return cls(
            id=uuid4(),
            appointment_id=visit.id,
            patient_id=visit.patient_id,
            doctor_id=visit.doctor_id,
            patient_name=visit.patient_name,
            doctor_name=visit.doctor_name,
            specialty=visit.specialty,
            facility_name=visit.facility_name,
            visit_date=visit.appointment_date,
            diagnosis=diagnosis,
            prescription=prescription,
            notes=notes.strip(),
            created_at=datetime.now(UTC),
            follow_up_recommended=follow_up_recommended,
            doctor_notes=doctor_notes,
        )

    def without_doctor_notes(self) -> MedicalReport:
        return replace(self, doctor_notes=None)
