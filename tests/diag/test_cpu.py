import os
import unittest
from diag.collectors.cpu import parse_top, parse_load_average

FIXTURE_DIR = os.path.join(os.path.dirname(__file__), "fixtures")


def load(name):
    with open(os.path.join(FIXTURE_DIR, name)) as fh:
        return fh.read()


class TestParseTop(unittest.TestCase):
    def setUp(self):
        self.result = parse_top(load("top.txt"))

    def test_extracts_all_processes(self):
        self.assertEqual(len(self.result["processes"]), 4)

    def test_extracts_pid_as_int(self):
        self.assertEqual(self.result["processes"][0]["pid"], 413)

    def test_extracts_cpu_as_float(self):
        self.assertEqual(self.result["processes"][0]["cpu_percent"], 38.1)

    def test_extracts_command_with_spaces(self):
        self.assertEqual(self.result["processes"][1]["command"], "Google Chrome He")

    def test_preserves_mem_suffix(self):
        self.assertEqual(self.result["processes"][1]["mem"], "859M+")

    def test_no_error_on_valid_input(self):
        self.assertIsNone(self.result["error"])

    def test_malformed_input_sets_error_without_raising(self):
        result = parse_top("no header here")
        self.assertIsNotNone(result["error"])


class TestParseLoadAverage(unittest.TestCase):
    def test_extracts_three_load_values(self):
        result = parse_load_average(load("top.txt"))
        self.assertEqual(result["load1"], 2.45)
        self.assertEqual(result["load5"], 3.12)
        self.assertEqual(result["load15"], 2.88)
        self.assertIsNone(result["error"])

    def test_missing_load_sets_error_without_raising(self):
        result = parse_load_average("nothing")
        self.assertIsNotNone(result["error"])


if __name__ == "__main__":
    unittest.main()
