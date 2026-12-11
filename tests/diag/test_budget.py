import unittest
from diag.budget import Budget, TOTAL_BUDGET_SECONDS


class FakeClock(object):
    """Manual clock for tests. Simulates elapsed time without real waiting."""

    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


class TestBudget(unittest.TestCase):
    def test_default_total_is_600_seconds(self):
        self.assertEqual(TOTAL_BUDGET_SECONDS, 600.0)
        self.assertEqual(Budget().total_seconds, 600.0)

    def test_elapsed_tracks_clock(self):
        clock = FakeClock()
        b = Budget(total_seconds=600.0, clock=clock)
        clock.advance(30.0)
        self.assertEqual(b.elapsed(), 30.0)

    def test_remaining_decreases(self):
        clock = FakeClock()
        b = Budget(total_seconds=600.0, clock=clock)
        clock.advance(100.0)
        self.assertEqual(b.remaining(), 500.0)

    def test_remaining_never_negative(self):
        clock = FakeClock()
        b = Budget(total_seconds=600.0, clock=clock)
        clock.advance(700.0)
        self.assertEqual(b.remaining(), 0.0)

    def test_exceeded_false_before_limit(self):
        clock = FakeClock()
        b = Budget(total_seconds=600.0, clock=clock)
        clock.advance(599.0)
        self.assertFalse(b.exceeded())

    def test_exceeded_true_at_limit(self):
        clock = FakeClock()
        b = Budget(total_seconds=600.0, clock=clock)
        clock.advance(600.0)
        self.assertTrue(b.exceeded())

    def test_allot_returns_requested_when_budget_is_ample(self):
        clock = FakeClock()
        b = Budget(total_seconds=600.0, clock=clock)
        self.assertEqual(b.allot(60.0), 60.0)

    def test_allot_clamps_to_remaining(self):
        clock = FakeClock()
        b = Budget(total_seconds=600.0, clock=clock)
        clock.advance(580.0)
        self.assertEqual(b.allot(60.0), 20.0)

    def test_allot_returns_zero_when_exhausted(self):
        clock = FakeClock()
        b = Budget(total_seconds=600.0, clock=clock)
        clock.advance(600.0)
        self.assertEqual(b.allot(60.0), 0.0)


if __name__ == "__main__":
    unittest.main()
