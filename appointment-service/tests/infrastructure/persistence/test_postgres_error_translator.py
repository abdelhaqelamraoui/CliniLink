
from types import SimpleNamespace

import pytest
from sqlalchemy.exc import IntegrityError

from app.application.exceptions.appointment_exceptions import (
    AppointmentSlotConflictError,
)
from app.infrastructure.persistence.postgres_error_translator import (
    OVERLAPPING_APPOINTMENTS_CONSTRAINT,
    raise_if_appointment_slot_conflict,
)


def make_integrity_error(
    *,
    sqlstate: str,
    constraint_name: str,
) -> IntegrityError:
    original_error = SimpleNamespace(
        sqlstate=sqlstate,
        diag=SimpleNamespace(constraint_name=constraint_name),
    )

    return IntegrityError(
        statement="INSERT INTO appointments",
        params={},
        orig=original_error,
    )


def test_translates_matching_postgres_exclusion_violation():
    error = make_integrity_error(
        sqlstate="23P01",
        constraint_name=OVERLAPPING_APPOINTMENTS_CONSTRAINT,
    )

    with pytest.raises(AppointmentSlotConflictError):
        raise_if_appointment_slot_conflict(error)


def test_does_not_translate_other_postgres_constraint_violations():
    error = make_integrity_error(
        sqlstate="23505",
        constraint_name=OVERLAPPING_APPOINTMENTS_CONSTRAINT,
    )

    assert raise_if_appointment_slot_conflict(error) is None


def test_does_not_translate_unrelated_exclusion_constraints():
    error = make_integrity_error(
        sqlstate="23P01",
        constraint_name="some_other_constraint",
    )

    assert raise_if_appointment_slot_conflict(error) is None
