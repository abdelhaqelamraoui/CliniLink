from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class SchedulingPolicy:
    """Scheduling rules that are configuration, not code."""

    clinic_tz: ZoneInfo = ZoneInfo("Europe/Paris")
    # Patients cannot cancel or move an appointment less than this before it starts.
    min_notice: timedelta = timedelta(hours=2)
    # A checked-in visit not completed this long after its end becomes EXPIRED.
    unfinished_grace: timedelta = timedelta(hours=4)
    clock: Callable[[], datetime] = field(default=lambda: datetime.now(UTC))

    def now(self) -> datetime:
        return self.clock()
