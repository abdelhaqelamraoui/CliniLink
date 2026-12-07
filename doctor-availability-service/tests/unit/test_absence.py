from datetime import datetime
from uuid import uuid4

import pytest

from app.domain.entities.absence import Absence


def test_create_absence() -> None:
    absence_id = uuid4()
    start = datetime(2026, 12, 10, 9, 0)
    end = datetime(2026, 12, 12, 17, 0)

    absence = Absence(
        id=absence_id,
        start_date=start,
        end_date=end,
        reason="Annual leave",
    )

    assert absence.id == absence_id
    assert absence.start_date == start
    assert absence.end_date == end
    assert absence.reason == "Annual leave"


def test_reject_end_date_before_start_date() -> None:
    with pytest.raises(ValueError, match="end_date must be after start_date"):
        Absence(
            id=uuid4(),
            start_date=datetime(2026, 12, 12, 17, 0),
            end_date=datetime(2026, 12, 10, 9, 0),
            reason="Annual leave",
        )


def test_reject_equal_start_and_end_dates() -> None:
    same_date = datetime(2026, 12, 10, 9, 0)

    with pytest.raises(ValueError, match="end_date must be after start_date"):
        Absence(
            id=uuid4(),
            start_date=same_date,
            end_date=same_date,
            reason="Annual leave",
        )
