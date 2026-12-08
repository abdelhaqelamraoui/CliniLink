"""Fixed-window rate limiter, in memory.

Each key (``user:<sub>`` or ``ip:<address>``) may make RATE_LIMIT_REQUESTS requests per
RATE_LIMIT_WINDOW_SECONDS. The counters live in this process: with several gateway instances,
each one counts on its own.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    limit: int
    remaining: int
    retry_after_seconds: int


class RateLimiter:
    def __init__(
        self, limit: int, window_seconds: float, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._limit = limit
        self._window = window_seconds
        self._clock = clock
        self._windows: dict[str, tuple[float, int]] = {}  # key -> (window start, count)
        self._last_prune = clock()

    def hit(self, key: str) -> RateLimitDecision:
        now = self._clock()
        self._prune(now)
        start, count = self._windows.get(key, (now, 0))
        if now - start >= self._window:
            start, count = now, 0
        reset_in = max(1, math.ceil(start + self._window - now))
        if count >= self._limit:
            return RateLimitDecision(False, self._limit, 0, reset_in)
        count += 1
        self._windows[key] = (start, count)
        return RateLimitDecision(True, self._limit, self._limit - count, reset_in)

    def _prune(self, now: float) -> None:
        """Forget finished windows, once per window, so memory stays bounded."""
        if now - self._last_prune < self._window:
            return
        self._last_prune = now
        self._windows = {
            key: value for key, value in self._windows.items() if now - value[0] < self._window
        }
