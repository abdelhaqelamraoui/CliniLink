"""The use cases with in-memory fakes: no database, HTTP or broker."""

from uuid import uuid4

import pytest

from app.application.dto.viewer import Viewer
from app.application.exceptions.report_exceptions import (
    AccessDeniedError,
    NotFoundError,
    UnavailableError,
)
from app.application.interfaces.appointment_service import AppointmentService
from app.application.interfaces.unit_of_work import UnitOfWork
from app.application.use_cases.create_report import CreateReportRequest, CreateReportUseCase
from app.application.use_cases.get_report import GetReportUseCase
from app.application.use_cases.list_pending_visits import ListPendingVisitsUseCase
from app.application.use_cases.list_reports import (
    ListDoctorReportsUseCase,
    ListPatientReportsUseCase,
)
from app.domain.entities.medical_report import MedicalReport
from app.domain.exceptions.report_exceptions import ReportExistsError, VisitNotCompletedError
from app.domain.repositories.report_repository import ReportRepository
from tests.factories import DOCTOR, OTHER, PATIENT, visit

DOCTOR_V = Viewer(DOCTOR, frozenset({"DOCTOR"}))
PATIENT_V = Viewer(PATIENT, frozenset({"PATIENT"}))
STAFF_V = Viewer(OTHER, frozenset({"STAFF"}))
OTHER_DOCTOR_V = Viewer(OTHER, frozenset({"DOCTOR"}))


class FakeReports(ReportRepository):
    def __init__(self) -> None:
        self.items: dict = {}
        self.fail: Exception | None = None

    def get_by_id(self, report_id):
        return self.items.get(report_id)

    def exists_for_appointment(self, appointment_id):
        return any(r.appointment_id == appointment_id for r in self.items.values())

    def add(self, report):
        if self.fail:
            raise self.fail
        self.items[report.id] = report

    def find_by_patient_id(self, patient_id):
        return [r for r in self.items.values() if r.patient_id == patient_id]

    def find_by_doctor_id(self, doctor_id):
        return [r for r in self.items.values() if r.doctor_id == doctor_id]


class FakeUnitOfWork(UnitOfWork):
    def __init__(self) -> None:
        self.report_repository = FakeReports()
        self.events: list[tuple] = []
        self.log: list[str] = []

    def record_event(self, routing_key, report, payload, correlation_id=None):
        self.events.append((routing_key, payload, correlation_id))

    def commit(self):
        self.log.append("commit")

    def rollback(self):
        self.log.append("rollback")


class FakeAppointments(AppointmentService):
    def __init__(self, *visits) -> None:
        self.visits = {v.id: v for v in visits}
        self.calls = 0
        self.down = False

    def get(self, appointment_id, doctor_id):
        self.calls += 1
        if self.down:
            raise UnavailableError("down")
        return self.visits.get(appointment_id)


@pytest.fixture
def uow() -> FakeUnitOfWork:
    return FakeUnitOfWork()


def request(v) -> CreateReportRequest:
    return CreateReportRequest(
        v.id,
        "Mild hypertension",
        doctor_notes="Private",
        follow_up_recommended=True,
        correlation_id="req-1",
    )


def test_a_report_and_its_event_are_committed_once(uow):
    v = visit()
    report = CreateReportUseCase(uow, FakeAppointments(v)).execute(request(v), DOCTOR_V)
    assert uow.report_repository.items == {report.id: report}
    assert uow.log == ["commit"]
    ((routing_key, payload, correlation_id),) = uow.events
    assert (routing_key, correlation_id) == ("report.created", "req-1")
    assert set(payload) == {"report_id", "appointment_id", "patient_id", "doctor_id"}


@pytest.mark.parametrize("viewer", [PATIENT_V, STAFF_V])
def test_only_doctors_write_and_appointment_service_is_not_asked(uow, viewer):
    v = visit()
    appointments = FakeAppointments(v)
    with pytest.raises(AccessDeniedError):
        CreateReportUseCase(uow, appointments).execute(request(v), viewer)
    assert appointments.calls == 0


def test_an_unknown_visit_and_another_doctors_visit_look_the_same(uow):
    v = visit()
    for appointments, viewer in (
        (FakeAppointments(), DOCTOR_V),
        (FakeAppointments(v), OTHER_DOCTOR_V),
    ):
        with pytest.raises(NotFoundError, match="Appointment not found."):
            CreateReportUseCase(uow, appointments).execute(request(v), viewer)


def test_only_the_visits_doctor_learns_that_a_report_exists(uow):
    v = visit()
    create = CreateReportUseCase(uow, FakeAppointments(v))
    create.execute(request(v), DOCTOR_V)
    with pytest.raises(ReportExistsError):
        create.execute(request(v), DOCTOR_V)
    with pytest.raises(NotFoundError, match="Appointment not found."):
        create.execute(request(v), OTHER_DOCTOR_V)


def test_nothing_is_stored_when_the_visit_is_not_completed_or_not_checked(uow):
    v = visit("CHECKED_IN")
    appointments = FakeAppointments(v)
    with pytest.raises(VisitNotCompletedError):
        CreateReportUseCase(uow, appointments).execute(request(v), DOCTOR_V)
    appointments.down = True
    with pytest.raises(UnavailableError):
        CreateReportUseCase(uow, appointments).execute(request(v), DOCTOR_V)
    assert uow.report_repository.items == {} and "commit" not in uow.log


def test_losing_a_race_rolls_back(uow):
    v = visit()
    uow.report_repository.fail = ReportExistsError("exists")
    with pytest.raises(ReportExistsError):
        CreateReportUseCase(uow, FakeAppointments(v)).execute(request(v), DOCTOR_V)
    assert uow.log == ["rollback"] and uow.events == []


@pytest.fixture
def stored(uow) -> MedicalReport:
    report = MedicalReport.write(visit(), diagnosis="Mild hypertension", doctor_notes="Private")
    uow.report_repository.add(report)
    return report


def test_who_reads_a_report(uow, stored):
    get = GetReportUseCase(uow)
    assert get.execute(stored.id, DOCTOR_V).doctor_notes == "Private"
    assert get.execute(stored.id, PATIENT_V).doctor_notes is None
    for viewer in (STAFF_V, OTHER_DOCTOR_V, Viewer(OTHER, frozenset({"PATIENT"}))):
        with pytest.raises(NotFoundError):
            get.execute(stored.id, viewer)
    with pytest.raises(NotFoundError):
        get.execute(uuid4(), DOCTOR_V)


def test_who_lists_reports(uow, stored):
    (mine,) = ListPatientReportsUseCase(uow).execute(PATIENT, PATIENT_V)
    assert mine.id == stored.id and mine.doctor_notes is None
    (written,) = ListDoctorReportsUseCase(uow).execute(DOCTOR, DOCTOR_V)
    assert written.doctor_notes == "Private"
    for viewer in (STAFF_V, DOCTOR_V):
        with pytest.raises(AccessDeniedError):
            ListPatientReportsUseCase(uow).execute(PATIENT, viewer)
    for viewer in (STAFF_V, PATIENT_V, OTHER_DOCTOR_V):
        with pytest.raises(AccessDeniedError):
            ListDoctorReportsUseCase(uow).execute(DOCTOR, viewer)


def test_only_doctors_list_pending_visits(uow):
    with pytest.raises(AccessDeniedError):
        ListPendingVisitsUseCase(uow).execute(STAFF_V)
