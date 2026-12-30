"""Domain objects shared by the tests."""

from datetime import date
from uuid import UUID, uuid4

from app.domain.value_objects.visit import Visit

PATIENT = UUID("00000000-0000-4000-8000-000000000001")
DOCTOR = UUID("00000000-0000-4000-8000-000000000002")
OTHER = UUID("00000000-0000-4000-8000-000000000009")


def visit(
    status: str = "COMPLETED", patient: UUID = PATIENT, day: date = date(2030, 1, 7)
) -> Visit:
    return Visit(
        uuid4(),
        patient,
        DOCTOR,
        status,
        day,
        patient_name="Amine Rahmani",
        doctor_name="Dr Daniel Lefevre",
        specialty="cardiology",
        facility_name="Clinique Pau Centre",
    )
