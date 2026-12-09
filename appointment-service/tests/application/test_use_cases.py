from datetime import date, timedelta
from uuid import uuid4

import pytest

from app.application.dto.viewer import Viewer
from app.application.exceptions.appointment_exceptions import (
    AccessDeniedError,
    AppointmentNotFoundError,
    IdempotencyKeyReusedError,
    NoticeTooShortError,
    SlotTakenError,
)
from app.application.exceptions.doctor_unavailable_error import (
    AvailabilityServiceUnavailableError,
    DoctorUnavailableError,
)
from app.application.use_cases.cancel_appointment import CancelAppointmentUseCase
from app.application.use_cases.cancel_for_doctor_absence import (
    CancelForDoctorAbsenceUseCase,
    DoctorAbsence,
)
from app.application.use_cases.complete_appointment import (
    CheckInAppointmentUseCase,
    CompleteAppointmentUseCase,
    MarkNoShowUseCase,
)
from app.application.use_cases.create_appointment import (
    CreateAppointmentRequest,
    CreateAppointmentUseCase,
)
from app.application.use_cases.expire_appointments import ExpireAppointmentsUseCase
from app.application.use_cases.get_doctor_daily_appointments import (
    GetDoctorDailyAppointmentsUseCase,
)
from app.application.use_cases.reschedule_appointment import (
    RescheduleAppointmentUseCase,
)
from app.domain.enums.appointment_status import AppointmentStatus as S
from app.domain.exceptions.appointment_exceptions import AppointmentCheckInError
from tests.conftest import DOCTOR, FACILITY, MONDAY, PATIENT, at, outbox
from tests.contracts import validate

PATIENT_V = Viewer(PATIENT, frozenset({"PATIENT"}), "Amine Rahmani")
DOCTOR_V = Viewer(DOCTOR, frozenset({"DOCTOR"}))
STAFF_V = Viewer(uuid4(), frozenset({"STAFF"}))
STRANGER = Viewer(uuid4(), frozenset({"PATIENT"}))


@pytest.fixture
def book(uow, availability, policy):
    def book(start=None, key=None, patient=PATIENT_V, doctor=DOCTOR):
        return CreateAppointmentUseCase(uow, availability, policy).execute(
            CreateAppointmentRequest(
                patient_id=patient.user_id,
                patient_name=patient.name,
                doctor_id=doctor,
                start_at=start or at(10),
                reason="Chest pain",
                idempotency_key=key,
                correlation_id="corr-1",
            )
        )

    return book


def events(db) -> list[tuple[str, dict]]:
    rows = outbox(db)
    for row in rows:
        validate(row.routing_key, row.envelope)
    return [(row.routing_key, row.envelope) for row in rows]


# ---------------------------------------------------------------------- booking


def test_booking_confirms_and_publishes_appointment_booked(book, db, availability):
    a = book()
    assert (a.status, a.facility_id, a.end_at, a.price.amount) == (
        S.CONFIRMED,
        FACILITY,
        at(10, 30),
        50,
    )
    assert (a.patient_name, a.doctor_name, a.facility_name) == (
        "Amine Rahmani",
        "Dr Daniel Lefevre",
        "Clinique Pau Centre",
    )
    assert availability.calls[-1][1:] == (MONDAY, at(10).time())
    [(key, env)] = events(db)
    assert key == "appointment.booked"
    assert env["aggregate_id"] == str(a.id) and env["aggregate_version"] == 1
    assert env["correlation_id"] == "corr-1"
    assert env["payload"]["appointment_date"] == "2030-01-07"
    assert (env["payload"]["start_time"], env["payload"]["end_time"]) == (
        "10:00",
        "10:30",
    )


def test_a_slot_cannot_be_booked_twice(book, db):
    book()
    with pytest.raises(SlotTakenError):
        book(patient=STRANGER)
    assert len(outbox(db)) == 1


def test_a_cancelled_slot_can_be_booked_again(book, uow, policy):
    first = book()
    CancelAppointmentUseCase(uow, policy).execute(first.id, PATIENT_V)
    assert book(patient=STRANGER).status == S.CONFIRMED


def test_unavailable_slots_are_refused_with_the_reason(book, availability):
    availability.absent.add(MONDAY)
    with pytest.raises(DoctorUnavailableError) as e:
        book()
    assert e.value.extra == {"reason": "DOCTOR_ABSENT"}


def test_nothing_is_booked_when_the_schedule_cannot_be_checked(book, availability, db):
    availability.down = True
    with pytest.raises(AvailabilityServiceUnavailableError):
        book()
    assert outbox(db) == []


def test_the_same_idempotency_key_returns_the_first_booking(book, db):
    first = book(key="k-1")
    assert book(key="k-1").id == first.id
    assert len(outbox(db)) == 1
    with pytest.raises(IdempotencyKeyReusedError):
        book(start=at(11), key="k-1")


# ------------------------------------------------------------- cancel / reschedule


def test_patients_cancel_with_enough_notice(book, uow, policy, clock, db):
    a = book()
    clock.now = at(8, 1)  # less than 2 hours before 10:00
    with pytest.raises(NoticeTooShortError):
        CancelAppointmentUseCase(uow, policy).execute(a.id, PATIENT_V)
    staff = CancelAppointmentUseCase(uow, policy).execute(
        a.id, STAFF_V, "Clinic closed"
    )
    assert (staff.status, staff.cancelled_by) == (S.CANCELLED, STAFF_V.user_id)
    key, env = events(db)[-1]
    assert key == "appointment.cancelled"
    assert env["payload"]["cancellation_reason"] == "Clinic closed"
    assert env["aggregate_version"] == 2


def test_strangers_cannot_see_or_cancel(book, uow, policy):
    a = book()
    with pytest.raises(AppointmentNotFoundError):
        CancelAppointmentUseCase(uow, policy).execute(a.id, STRANGER)


def test_reschedule_checks_the_new_slot_and_reports_the_previous_time(
    book, uow, availability, policy, db
):
    a = book()
    book(start=at(11), patient=STRANGER)
    use_case = RescheduleAppointmentUseCase(uow, availability, policy)
    with pytest.raises(SlotTakenError):
        use_case.execute(a.id, at(11), PATIENT_V)
    with pytest.raises(DoctorUnavailableError):
        use_case.execute(a.id, at(18), PATIENT_V)
    moved = use_case.execute(a.id, at(14), PATIENT_V)
    assert (moved.start_at, moved.end_at, moved.version) == (at(14), at(14, 30), 2)
    key, env = events(db)[-1]
    assert key == "appointment.rescheduled"
    p = env["payload"]
    assert (p["start_time"], p["previous_start_time"], p["previous_end_time"]) == (
        "14:00",
        "10:00",
        "10:30",
    )


# ---------------------------------------------------------------- care team


def test_care_team_lifecycle(book, uow, policy, clock, db):
    a = book()
    with pytest.raises(AccessDeniedError):
        CheckInAppointmentUseCase(uow, policy).execute(a.id, PATIENT_V)
    clock.now = at(9, 50)
    CheckInAppointmentUseCase(uow, policy).execute(a.id, STAFF_V)
    done = CompleteAppointmentUseCase(uow, policy).execute(a.id, DOCTOR_V)
    assert (done.status, done.version) == (S.COMPLETED, 3)
    assert [k for k, _ in events(db)] == [
        "appointment.booked",
        "appointment.checked_in",
        "appointment.completed",
    ]


def test_check_in_too_early_is_refused(book, uow, policy):
    a = book(start=at(16))
    with pytest.raises(AppointmentCheckInError):
        CheckInAppointmentUseCase(uow, policy).execute(a.id, STAFF_V)


def test_no_show(book, uow, policy, clock, db):
    a = book()
    clock.now = at(10, 15)
    assert MarkNoShowUseCase(uow, policy).execute(a.id, DOCTOR_V).status == S.NO_SHOW
    assert events(db)[-1][0] == "appointment.no_show"


def test_doctor_daily_list(book, uow, policy):
    book()
    book(start=at(9, day=MONDAY + timedelta(days=1)))
    use_case = GetDoctorDailyAppointmentsUseCase(uow, policy)
    assert [a.start_at for a in use_case.execute(DOCTOR, MONDAY, DOCTOR_V)] == [at(10)]
    with pytest.raises(AccessDeniedError):
        use_case.execute(DOCTOR, MONDAY, PATIENT_V)


# ---------------------------------------------------------------- automatic


def test_the_job_cancels_late_patients_and_expires_unfinished_visits(
    book, uow, policy, clock, db
):
    late = book()
    visit = book(start=at(9))
    clock.now = at(8, 55)
    CheckInAppointmentUseCase(uow, policy).execute(visit.id, STAFF_V)
    clock.now = at(10, 7)
    assert ExpireAppointmentsUseCase(uow, policy).execute() == 1
    assert uow.appointment_repository.get_by_id(late.id).status == S.AUTO_CANCELLED_LATE
    clock.now = at(13, 31)  # 09:30 end + 4 h
    assert ExpireAppointmentsUseCase(uow, policy).execute() == 1
    assert uow.appointment_repository.get_by_id(visit.id).status == S.EXPIRED
    assert ExpireAppointmentsUseCase(uow, policy).execute() == 0
    assert [k for k, _ in events(db)][-2:] == [
        "appointment.auto_cancelled_late",
        "appointment.expired",
    ]


def test_a_doctor_absence_cancels_the_appointments_in_range_once(book, uow, policy, db):
    inside = book()
    outside = book(start=at(10, day=date(2030, 1, 9)))
    other_doctor = book(doctor=uuid4(), patient=STRANGER)
    absence = DoctorAbsence(
        uuid4(), "corr-abs", uuid4(), DOCTOR, MONDAY, date(2030, 1, 8)
    )
    use_case = CancelForDoctorAbsenceUseCase(uow, policy)
    assert use_case.execute(absence) == 1
    assert use_case.execute(absence) == 0  # redelivered
    repo = uow.appointment_repository
    assert repo.get_by_id(inside.id).status == S.CANCELLED_DOCTOR_ABSENT
    assert repo.get_by_id(outside.id).status == S.CONFIRMED
    assert repo.get_by_id(other_doctor.id).status == S.CONFIRMED
    key, env = events(db)[-1]
    assert key == "appointment.cancelled_doctor_absent"
    assert env["correlation_id"] == "corr-abs"
    assert env["payload"]["absence_id"] == str(absence.absence_id)
