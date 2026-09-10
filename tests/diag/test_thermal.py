import os
import unittest
from diag.collectors.thermal import parse_therm

FIXTURE_DIR = os.path.join(os.path.dirname(__file__), "fixtures")


def load(name):
    with open(os.path.join(FIXTURE_DIR, name)) as fh:
        return fh.read()


class TestParseTherm(unittest.TestCase):
    def test_no_warning_means_full_speed(self):
        result = parse_therm(load("pmset_therm.txt"))
        self.assertEqual(result["cpu_speed_limit"], 100)
        self.assertFalse(result["has_thermal_warning"])
        self.assertIsNone(result["error"])

    def test_extracts_speed_limit_when_throttled(self):
        result = parse_therm(load("pmset_therm_throttled.txt"))
        self.assertEqual(result["cpu_speed_limit"], 62)
        self.assertTrue(result["has_thermal_warning"])

    def test_keeps_raw_output(self):
        text = load("pmset_therm_throttled.txt")
        result = parse_therm(text)
        self.assertIn("CPU_Speed_Limit", result["raw"])

    def test_empty_input_defaults_to_full_speed(self):
        result = parse_therm("")
        self.assertEqual(result["cpu_speed_limit"], 100)
        self.assertFalse(result["has_thermal_warning"])


if __name__ == "__main__":
    unittest.main()
