import os
import unittest
from diag.collectors.agents import parse_launchctl_list

FIXTURE_DIR = os.path.join(os.path.dirname(__file__), "fixtures")


def load(name):
    with open(os.path.join(FIXTURE_DIR, name)) as fh:
        return fh.read()


class TestParseLaunchctlList(unittest.TestCase):
    def setUp(self):
        self.result = parse_launchctl_list(load("launchctl_list.txt"))

    def test_extracts_all_services(self):
        self.assertEqual(len(self.result["services"]), 5)

    def test_parses_running_service_pid(self):
        svc = self.result["services"][0]
        self.assertEqual(svc["pid"], 66760)
        self.assertEqual(svc["label"], "com.apple.trustd.agent")

    def test_dash_pid_becomes_none(self):
        self.assertIsNone(self.result["services"][1]["pid"])

    def test_negative_status_is_parsed(self):
        self.assertEqual(self.result["services"][0]["status"], -9)

    def test_failing_collects_nonzero_status(self):
        labels = [s["label"] for s in self.result["failing"]]
        self.assertIn("com.apple.trustd.agent", labels)
        self.assertIn("com.example.brokenagent", labels)

    def test_failing_excludes_healthy_services(self):
        labels = [s["label"] for s in self.result["failing"]]
        self.assertNotIn("com.apple.Finder", labels)

    def test_no_error_on_valid_input(self):
        self.assertIsNone(self.result["error"])

    def test_header_only_sets_error(self):
        result = parse_launchctl_list("PID\tStatus\tLabel\n")
        self.assertIsNotNone(result["error"])


if __name__ == "__main__":
    unittest.main()
