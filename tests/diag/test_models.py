import unittest
from diag.models import Finding, sort_findings


class TestFinding(unittest.TestCase):
    def test_finding_holds_all_fields(self):
        f = Finding(
            severity="critical",
            title="Chrome is using 340% CPU",
            evidence="340.2%",
            why="It takes CPU time from other processes",
            action_cmd="kill -9 61442",
            action_expect="Kills the process and frees the CPU",
        )
        self.assertEqual(f.severity, "critical")
        self.assertEqual(f.title, "Chrome is using 340% CPU")
        self.assertEqual(f.action_cmd, "kill -9 61442")

    def test_sort_findings_orders_by_severity(self):
        info = Finding("info", "i", "e", "w", "c", "x")
        crit = Finding("critical", "c", "e", "w", "c", "x")
        warn = Finding("warning", "w", "e", "w", "c", "x")
        result = sort_findings([info, crit, warn])
        self.assertEqual([f.severity for f in result], ["critical", "warning", "info"])

    def test_sort_findings_is_stable_within_severity(self):
        a = Finding("warning", "first", "e", "w", "c", "x")
        b = Finding("warning", "second", "e", "w", "c", "x")
        result = sort_findings([a, b])
        self.assertEqual([f.title for f in result], ["first", "second"])

    def test_sort_findings_handles_empty(self):
        self.assertEqual(sort_findings([]), [])


if __name__ == "__main__":
    unittest.main()
