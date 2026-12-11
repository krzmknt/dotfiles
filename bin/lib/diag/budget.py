"""Tracks the overall time budget.

A measurement that takes longer than 600 seconds is itself a sign that
something is wrong with the system, so an overrun is cut short and reported
as a finding.
"""

import time
from typing import Callable, Optional

TOTAL_BUDGET_SECONDS = 600.0


class Budget(object):
    def __init__(self, total_seconds=TOTAL_BUDGET_SECONDS, clock=None):
        # type: (float, Optional[Callable[[], float]]) -> None
        self.total_seconds = total_seconds
        self._clock = clock if clock is not None else time.monotonic
        self._start = self._clock()

    def elapsed(self):
        # type: () -> float
        return self._clock() - self._start

    def remaining(self):
        # type: () -> float
        return max(0.0, self.total_seconds - self.elapsed())

    def exceeded(self):
        # type: () -> bool
        return self.elapsed() >= self.total_seconds

    def allot(self, requested):
        # type: (float) -> float
        """Return the smaller of the requested seconds and the time remaining."""
        return min(requested, self.remaining())
