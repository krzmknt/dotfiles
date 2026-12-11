import unittest
from diag.runner import run, CommandResult


class TestRun(unittest.TestCase):
    def test_successful_command_captures_stdout(self):
        r = run(["echo", "hello"], timeout=5.0)
        self.assertTrue(r.ok)
        self.assertEqual(r.stdout.strip(), "hello")
        self.assertIsNone(r.error)
        self.assertFalse(r.timed_out)

    def test_nonzero_exit_is_not_ok_but_keeps_output(self):
        r = run(["sh", "-c", "echo out; echo err >&2; exit 3"], timeout=5.0)
        self.assertFalse(r.ok)
        self.assertEqual(r.stdout.strip(), "out")
        self.assertEqual(r.stderr.strip(), "err")
        self.assertIsNotNone(r.error)

    def test_missing_binary_returns_error_not_exception(self):
        r = run(["this-binary-does-not-exist-xyz"], timeout=5.0)
        self.assertFalse(r.ok)
        self.assertIsNotNone(r.error)
        self.assertFalse(r.timed_out)

    def test_missing_binary_error_names_the_command(self):
        r = run(["this-binary-does-not-exist-xyz"], timeout=5.0)
        self.assertEqual(r.error, "command not found: this-binary-does-not-exist-xyz")

    def test_timeout_is_flagged(self):
        r = run(["sleep", "5"], timeout=0.2)
        self.assertFalse(r.ok)
        self.assertTrue(r.timed_out)
        self.assertIsNotNone(r.error)

    def test_zero_timeout_does_not_run(self):
        r = run(["echo", "hello"], timeout=0.0)
        self.assertFalse(r.ok)
        self.assertTrue(r.timed_out)


if __name__ == "__main__":
    unittest.main()
