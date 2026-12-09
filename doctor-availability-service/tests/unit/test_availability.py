from datetime import time

import pytest

from app.domain.entities.availability import WorkingDay, full_week, validate_week


def test_a_working_day_must_end_after_it_starts():
    with pytest.raises(ValueError):
        WorkingDay(1, True, time(17), time(9))


@pytest.mark.parametrize("weekday", [0, 8])
def test_weekday_is_iso(weekday):
    with pytest.raises(ValueError):
        WorkingDay(weekday, True, time(9), time(17))


def test_full_week_fills_missing_days_as_disabled():
    week = full_week([WorkingDay(3, True, time(8), time(12))])
    assert [d.weekday for d in week] == [1, 2, 3, 4, 5, 6, 7]
    assert [d.enabled for d in week] == [False, False, True, False, False, False, False]


def test_a_weekday_may_appear_once():
    with pytest.raises(ValueError):
        validate_week(
            [
                WorkingDay(1, True, time(9), time(12)),
                WorkingDay(1, True, time(14), time(17)),
            ]
        )


def test_a_disabled_day_contains_nothing():
    assert not WorkingDay(1, False, time(9), time(17)).contains(time(10), time(10, 30))
