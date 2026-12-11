import os
import unittest
from unittest.mock import patch

from diag.budget import Budget
from diag.collectors.storage import (
    _pick_drill_down_targets,
    collect,
    parse_df,
    parse_snapshots,
    parse_du,
)
from diag.runner import CommandResult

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


def ok_result(stdout):
    return CommandResult(ok=True, stdout=stdout, stderr="")


def timed_out_result():
    return CommandResult(ok=False, stdout="", stderr="", error="timed out",
                          timed_out=True)


class TestPickDrillDownTargets(unittest.TestCase):
    def test_skips_descendants_of_already_selected_targets(self):
        # du -d 2 emits both /h/A and /h/A/child as separate rows when both
        # are large. Drilling the child adds nothing over drilling the
        # parent, so it must not consume one of the limited drill-down slots
        # -- that slot should go to a sibling large directory instead.
        home = "/h"
        dirs = [
            {"path": "/h/A", "bytes": 60 * 1024 ** 3},
            {"path": "/h/A/child", "bytes": 55 * 1024 ** 3},
            {"path": "/h/B", "bytes": 20 * 1024 ** 3},
        ]
        targets = _pick_drill_down_targets(dirs, home)
        self.assertIn("/h/A", targets)
        self.assertIn("/h/B", targets)
        self.assertNotIn("/h/A/child", targets)

    def test_prefix_lookalike_is_not_treated_as_descendant(self):
        home = "/h"
        dirs = [
            {"path": "/h/Library", "bytes": 60 * 1024 ** 3},
            {"path": "/h/Lib", "bytes": 20 * 1024 ** 3},
        ]
        targets = _pick_drill_down_targets(dirs, home)
        self.assertIn("/h/Library", targets)
        self.assertIn("/h/Lib", targets)


class TestCollectDrillDown(unittest.TestCase):
    """Behaviour of collect()'s second pass (drilling into large directories).

    Running du for real takes minutes, so diag.collectors.storage.run is
    replaced to control the sequence of calls.
    """

    def setUp(self):
        self.home = "/Users/test"

    def _first_pass_stdout(self):
        # home itself (90G) + two drill-down targets (>=5G) + one small directory
        return (
            "94371840\t/Users/test\n"
            "62914560\t/Users/test/Library\n"
            "10485760\t/Users/test/Developer\n"
            "1048576\t/Users/test/Downloads\n"
        )

    def test_merges_second_pass_rows_and_sets_deep_scanned(self):
        first = ok_result(self._first_pass_stdout())
        second_library = ok_result(
            "62914560\t/Users/test/Library\n"
            "37748736\t/Users/test/Library/Application Support\n"
        )
        second_developer = ok_result(
            "10485760\t/Users/test/Developer\n"
            "8388608\t/Users/test/Developer/Xcode\n"
        )

        calls = [ok_result(""), ok_result(""), first, second_library, second_developer]

        def fake_run(argv, timeout):
            return calls.pop(0)

        with patch("diag.collectors.storage.run", side_effect=fake_run):
            budget = Budget(total_seconds=600.0)
            result = collect(budget, self.home)

        paths = [d["path"] for d in result["dirs"]]
        self.assertIn("/Users/test/Library/Application Support", paths)
        self.assertIn("/Users/test/Developer/Xcode", paths)
        self.assertEqual(
            set(result["deep_scanned"]),
            {"/Users/test/Library", "/Users/test/Developer"},
        )
        # sizes remain sorted descending after merge
        sizes = [d["bytes"] for d in result["dirs"]]
        self.assertEqual(sizes, sorted(sizes, reverse=True))

    def test_drill_down_timeout_keeps_first_pass_data(self):
        first = ok_result(self._first_pass_stdout())
        calls = [ok_result(""), ok_result(""), first, timed_out_result(), timed_out_result()]

        def fake_run(argv, timeout):
            return calls.pop(0)

        with patch("diag.collectors.storage.run", side_effect=fake_run):
            budget = Budget(total_seconds=600.0)
            result = collect(budget, self.home)

        paths = [d["path"] for d in result["dirs"]]
        self.assertIn("/Users/test/Library", paths)
        self.assertIn("/Users/test/Developer", paths)
        self.assertEqual(result["deep_scanned"], [])
        self.assertFalse(result["du_truncated"])


if __name__ == "__main__":
    unittest.main()
