"""全体の時間予算を管理する。

600 秒を超えた計測自体がシステム異常の兆候なので、
超過は打ち切ったうえで所見として報告する。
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
        """要求された秒数と残り時間の小さい方を返す。"""
        return min(requested, self.remaining())
