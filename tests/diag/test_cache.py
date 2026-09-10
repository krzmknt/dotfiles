import json
import os
import shutil
import tempfile
import unittest
from diag.cache import Cache, default_root


class TestCache(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = os.path.join(self.tmp, "diag")
        self.cache = Cache(self.root)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_default_root_is_under_cache_dir(self):
        self.assertTrue(default_root().endswith(os.path.join(".cache", "diag")))

    def test_has_report_false_when_empty(self):
        self.assertFalse(self.cache.has_report())

    def test_write_report_creates_file(self):
        path = self.cache.write_report("<html>hi</html>")
        self.assertTrue(os.path.exists(path))
        with open(path) as fh:
            self.assertEqual(fh.read(), "<html>hi</html>")

    def test_has_report_true_after_write(self):
        self.cache.write_report("<html>hi</html>")
        self.assertTrue(self.cache.has_report())

    def test_write_replaces_previous_report(self):
        self.cache.write_report("<html>old</html>")
        self.cache.write_report("<html>new</html>")
        with open(self.cache.report_path()) as fh:
            self.assertEqual(fh.read(), "<html>new</html>")

    def test_write_clears_stale_files(self):
        os.makedirs(self.root, exist_ok=True)
        stale = os.path.join(self.root, "stale-2020.html")
        with open(stale, "w") as fh:
            fh.write("old")
        self.cache.write_report("<html>new</html>")
        self.assertFalse(os.path.exists(stale))

    def test_only_expected_files_remain_after_write(self):
        self.cache.write_report("<html>new</html>")
        remaining = sorted(os.listdir(self.root))
        self.assertEqual(remaining, ["report.html"])

    def test_no_temp_files_left_behind(self):
        self.cache.write_report("<html>new</html>")
        leftovers = [n for n in os.listdir(self.root) if n.startswith(".")
                     or n.endswith(".tmp")]
        self.assertEqual(leftovers, [])

    def test_write_json_stores_payload(self):
        path = self.cache.write_json({"ok": True})
        with open(path) as fh:
            self.assertEqual(json.load(fh), {"ok": True})

    def test_clear_removes_everything(self):
        self.cache.write_report("<html>hi</html>")
        self.cache.clear()
        self.assertFalse(self.cache.has_report())

    def test_clear_on_missing_dir_does_not_raise(self):
        Cache(os.path.join(self.tmp, "never-created")).clear()


if __name__ == "__main__":
    unittest.main()
