import os
import unittest
from diag.collectors.memory import parse_vm_stat

FIXTURE_DIR = os.path.join(os.path.dirname(__file__), "fixtures")


def load(name):
    with open(os.path.join(FIXTURE_DIR, name)) as fh:
        return fh.read()


class TestParseVmStat(unittest.TestCase):
    def setUp(self):
        self.result = parse_vm_stat(load("vm_stat.txt"))

    def test_extracts_page_size(self):
        self.assertEqual(self.result["page_size_bytes"], 16384)

    def test_extracts_free_pages(self):
        self.assertEqual(self.result["pages"]["free"], 6465)

    def test_computes_free_bytes(self):
        self.assertEqual(self.result["free_bytes"], 6465 * 16384)

    def test_computes_compressed_bytes(self):
        # uses "Pages occupied by compressor"
        self.assertEqual(self.result["compressed_bytes"], 123456 * 16384)

    def test_extracts_swap_counters(self):
        self.assertEqual(self.result["swapins"], 5986)
        self.assertEqual(self.result["swapouts"], 173412)

    def test_no_error_on_valid_input(self):
        self.assertIsNone(self.result["error"])

    def test_malformed_input_sets_error_without_raising(self):
        result = parse_vm_stat("this is not vm_stat output")
        self.assertIsNotNone(result["error"])

    def test_empty_input_sets_error_without_raising(self):
        result = parse_vm_stat("")
        self.assertIsNotNone(result["error"])


if __name__ == "__main__":
    unittest.main()
