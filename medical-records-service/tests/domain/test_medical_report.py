from dataclasses import replace

import pytest

from app.domain.entities.medical_report import MedicalReport
from app.domain.exceptions.report_exceptions import InvalidReportError, VisitNotCompletedError
from tests.factories import visit


def test_a_report_takes_its_patient_and_doctor_from_the_visit():
    v = visit()
    r = MedicalReport.write(
        v, diagnosis=" Mild hypertension ", prescription=" Amlodipine\n", notes=" Rest "
    )
    assert (r.appointment_id, r.patient_id, r.doctor_id) == (v.id, v.patient_id, v.doctor_id)
    assert (r.patient_name, r.doctor_name) == (v.patient_name, v.doctor_name)
    assert (r.specialty, r.facility_name) == (v.specialty, v.facility_name)
    assert r.visit_date == v.appointment_date and r.created_at.tzinfo is not None
    assert (r.diagnosis, r.prescription, r.notes) == ("Mild hypertension", "Amlodipine", "Rest")


@pytest.mark.parametrize("status", ["CONFIRMED", "CHECKED_IN", "CANCELLED", "EXPIRED", "NO_SHOW"])
def test_only_a_completed_visit_gets_a_report(status):
    with pytest.raises(VisitNotCompletedError):
        MedicalReport.write(visit(status), diagnosis="Mild hypertension")


def test_the_table_23_fields_are_optional():
    r = MedicalReport.write(visit(), diagnosis="Mild hypertension", doctor_notes="  ")
    assert r.follow_up_recommended is None and r.doctor_notes is None


@pytest.mark.parametrize(
    "fields",
    [
        {"diagnosis": "  xxxx  "},
        {"diagnosis": "x" * 1001},
        {"diagnosis": "Mild hypertension", "prescription": "x" * 2001},
        {"diagnosis": "Mild hypertension", "doctor_notes": "x" * 3001},
    ],
)
def test_a_new_report_respects_the_limits(fields):
    with pytest.raises(InvalidReportError):
        MedicalReport.write(visit(), **fields)


def test_an_older_longer_report_can_still_be_rebuilt():
    r = MedicalReport.write(visit(), diagnosis="Mild hypertension")
    assert len(replace(r, diagnosis="x" * 5000).diagnosis) == 5000


def test_doctor_notes_can_be_left_out():
    r = MedicalReport.write(visit(), diagnosis="Mild hypertension", doctor_notes="Private")
    assert r.without_doctor_notes().doctor_notes is None
    assert r.doctor_notes == "Private"
