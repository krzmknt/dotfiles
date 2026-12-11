import re
import unittest
from diag.models import Finding
from diag.report import render


def sample_data():
    return {
        "cpu": {"processes": [], "load1": 1.0, "load5": 1.0, "load15": 1.0,
                "error": None},
        "memory": {"free_bytes": 0, "swapouts": 0, "error": None},
        "storage": {"volumes": [], "snapshots": [], "dirs": []},
        "thermal": {"cpu_speed_limit": 100},
        "agents": {"services": [], "failing": []},
    }


class TestRender(unittest.TestCase):
    def test_produces_full_html_document(self):
        html = render([], sample_data(), "2026-09-10 16:00:00")
        self.assertIn("<!DOCTYPE html>", html)
        self.assertIn("</html>", html)

    def test_healthy_system_states_no_problems(self):
        html = render([], sample_data(), "2026-09-10 16:00:00")
        self.assertIn("No problems found", html)

    def test_finding_title_appears(self):
        f = Finding("critical", "Chrome is runaway", "340%", "slows down",
                    "kill 123", "kills it")
        html = render([f], sample_data(), "2026-09-10 16:00:00")
        self.assertIn("Chrome is runaway", html)

    def test_action_command_and_effect_both_appear(self):
        f = Finding("critical", "T", "E", "W", "kill -9 61442",
                    "Kills the process")
        html = render([f], sample_data(), "2026-09-10 16:00:00")
        self.assertIn("kill -9 61442", html)
        self.assertIn("Kills the process", html)

    def test_escapes_html_in_finding_text(self):
        f = Finding("info", "<script>alert(1)</script>", "e", "w", "c", "x")
        html = render([f], sample_data(), "2026-09-10 16:00:00")
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_no_external_resources(self):
        f = Finding("critical", "T", "E", "W", "C", "X")
        html = render([f], sample_data(), "2026-09-10 16:00:00")
        # no external references at all (the report is opened via file://)
        self.assertNotIn("http://", html)
        self.assertNotIn("https://", html)
        self.assertIsNone(re.search(r'<script\s+src=', html))
        self.assertIsNone(re.search(r'<link\s+[^>]*rel=["\']stylesheet', html))

    def test_includes_generated_timestamp(self):
        html = render([], sample_data(), "2026-09-10 16:00:00")
        self.assertIn("2026-09-10 16:00:00", html)

    def test_supports_dark_mode(self):
        html = render([], sample_data(), "2026-09-10 16:00:00")
        self.assertIn("prefers-color-scheme", html)

    def test_critical_findings_render_before_info(self):
        crit = Finding("critical", "CRITICAL_MARKER", "e", "w", "c", "x")
        info = Finding("info", "INFO_MARKER", "e", "w", "c", "x")
        html = render([crit, info], sample_data(), "2026-09-10 16:00:00")
        self.assertLess(html.index("CRITICAL_MARKER"), html.index("INFO_MARKER"))


if __name__ == "__main__":
    unittest.main()
