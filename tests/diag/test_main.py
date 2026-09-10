import unittest
from diag.__main__ import parse_args


class TestParseArgs(unittest.TestCase):
    def test_no_args_means_fresh_diagnosis(self):
        args = parse_args([])
        self.assertFalse(args.show)
        self.assertFalse(args.json)
        self.assertFalse(args.tty)

    def test_show_flag(self):
        self.assertTrue(parse_args(["--show"]).show)

    def test_json_flag(self):
        self.assertTrue(parse_args(["--json"]).json)

    def test_tty_flag(self):
        self.assertTrue(parse_args(["--tty"]).tty)


class TestMainShowWithoutCache(unittest.TestCase):
    def test_show_without_cache_returns_nonzero(self):
        import os
        import shutil
        import tempfile
        from diag.__main__ import main

        tmp = tempfile.mkdtemp()
        try:
            os.environ["DIAG_CACHE_ROOT"] = os.path.join(tmp, "empty")
            self.assertNotEqual(main(["--show"]), 0)
        finally:
            os.environ.pop("DIAG_CACHE_ROOT", None)
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
