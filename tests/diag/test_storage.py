import os
import unittest
from diag.collectors.storage import parse_df, parse_snapshots, parse_du

FIXTURE_DIR = os.path.join(os.path.dirname(__file__), "fixtures")


def load(name):
    with open(os.path.join(FIXTURE_DIR, name)) as fh:
        return fh.read()


class TestParseDf(unittest.TestCase):
    def setUp(self):
        self.result = parse_df(load("df.txt"))

    def test_extracts_all_volumes(self):
        self.assertEqual(len(self.result["volumes"]), 3)

    def test_converts_1k_blocks_to_bytes(self):
        root = self.result["volumes"][0]
        self.assertEqual(root["total_bytes"], 482797652 * 1024)
        self.assertEqual(root["available_bytes"], 36282468 * 1024)

    def test_extracts_capacity_as_int(self):
        self.assertEqual(self.result["volumes"][0]["capacity_percent"], 33)

    def test_extracts_mount_point_with_slashes(self):
        self.assertEqual(self.result["volumes"][2]["mounted_on"], "/System/Volumes/Data")

    def test_no_error_on_valid_input(self):
        self.assertIsNone(self.result["error"])

    def test_header_only_sets_error(self):
        result = parse_df("Filesystem 1024-blocks Used Available Capacity Mounted on")
        self.assertIsNotNone(result["error"])


class TestParseSnapshots(unittest.TestCase):
    def test_extracts_snapshot_names(self):
        result = parse_snapshots(load("tmutil_snapshots.txt"))
        self.assertEqual(len(result["snapshots"]), 2)
        self.assertEqual(
            result["snapshots"][0], "com.apple.TimeMachine.2026-09-08-120000.local"
        )

    def test_no_snapshots_is_not_an_error(self):
        result = parse_snapshots("Snapshots for volume group containing disk /:\n")
        self.assertEqual(result["snapshots"], [])
        self.assertIsNone(result["error"])

    def test_excludes_os_update_snapshots(self):
        text = (
            "Snapshots for volume group containing disk /:\n"
            "com.apple.os.update-4F924A53E8EA3C9CA6FCEF6E91C25B515F6918A1\n"
            "com.apple.os.update-MSUPrepareUpdate\n"
            "com.apple.TimeMachine.2026-09-08-120000.local\n"
        )
        result = parse_snapshots(text)
        self.assertEqual(result["snapshots"], ["com.apple.TimeMachine.2026-09-08-120000.local"])


class TestParseDu(unittest.TestCase):
    def setUp(self):
        self.result = parse_du(load("du.txt"))

    def test_converts_kb_to_bytes(self):
        self.assertEqual(self.result["dirs"][0]["bytes"], 19922944 * 1024)

    def test_extracts_path(self):
        self.assertEqual(self.result["dirs"][0]["path"], "/Users/test")

    def test_sorts_descending_by_size(self):
        sizes = [d["bytes"] for d in self.result["dirs"]]
        self.assertEqual(sizes, sorted(sizes, reverse=True))

    def test_malformed_lines_are_skipped_not_fatal(self):
        result = parse_du("garbage line\n1024\t/tmp/x\n")
        self.assertEqual(len(result["dirs"]), 1)
        self.assertIsNone(result["error"])

    def test_children_sort_below_parent_by_size(self):
        paths = [d["path"] for d in self.result["dirs"]]
        self.assertEqual(paths, [
            "/Users/test",
            "/Users/test/Library/Caches",
            "/Users/test/Downloads",
            "/Users/test/Documents",
        ])


if __name__ == "__main__":
    unittest.main()
