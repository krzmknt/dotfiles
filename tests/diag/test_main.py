import io
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from diag.__main__ import _render_tty, main, parse_args
from diag.models import Finding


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


class _MainTestCase(unittest.TestCase):
    """Runs main() against a temp cache dir, as if on macOS, with stderr captured."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.cache_root = os.path.join(self.tmp, "cache")
        patches = [
            mock.patch.dict(os.environ, {"DIAG_CACHE_ROOT": self.cache_root}),
            mock.patch("diag.__main__.sys.platform", "darwin"),
            mock.patch("diag.__main__.sys.stderr", new_callable=io.StringIO),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def stderr(self):
        import diag.__main__ as m

        return m.sys.stderr.getvalue()

    def write_cached_report(self):
        from diag.cache import Cache

        Cache(self.cache_root).write_report("<html></html>")


class TestMainShowWithoutCache(_MainTestCase):
    def test_show_without_cache_returns_nonzero(self):
        self.assertNotEqual(main(["--show"]), 0)
        self.assertIn("no cached report found", self.stderr())


class TestMainShowOpen(_MainTestCase):
    def test_show_opens_cached_report(self):
        self.write_cached_report()
        ok = subprocess.CompletedProcess(["open"], 0)
        with mock.patch("diag.__main__.subprocess.run", return_value=ok) as run:
            self.assertEqual(main(["--show"]), 0)
        self.assertEqual(run.call_args[0][0][0], "open")

    def test_show_returns_nonzero_when_open_fails(self):
        self.write_cached_report()
        failed = subprocess.CompletedProcess(["open"], 1)
        with mock.patch("diag.__main__.subprocess.run", return_value=failed):
            self.assertEqual(main(["--show"]), 1)
        self.assertIn("`open` exited with status 1", self.stderr())

    def test_show_returns_nonzero_when_open_is_missing(self):
        self.write_cached_report()
        with mock.patch("diag.__main__.subprocess.run",
                        side_effect=FileNotFoundError("open")):
            self.assertEqual(main(["--show"]), 1)
        self.assertIn("could not run `open`", self.stderr())


class TestMainPlatformCheck(_MainTestCase):
    def test_non_macos_exits_with_clear_error(self):
        with mock.patch("diag.__main__.sys.platform", "linux"), \
                mock.patch("diag.__main__.run_diagnosis") as run_diagnosis:
            self.assertEqual(main([]), 2)
        run_diagnosis.assert_not_called()
        self.assertIn("only supports macOS", self.stderr())
        self.assertIn("linux", self.stderr())


class TestMainInterrupt(_MainTestCase):
    def test_ctrl_c_exits_130_without_writing_report(self):
        with mock.patch("diag.__main__.run_diagnosis",
                        side_effect=KeyboardInterrupt):
            self.assertEqual(main(["--tty"]), 130)
        self.assertIn("interrupted", self.stderr())
        self.assertFalse(os.path.exists(os.path.join(self.cache_root, "report.html")))


class TestHelp(unittest.TestCase):
    def test_help_describes_default_behaviour(self):
        out = io.StringIO()
        with mock.patch("sys.stdout", out), self.assertRaises(SystemExit) as cm:
            parse_args(["--help"])
        self.assertEqual(cm.exception.code, 0)
        text = out.getvalue()
        self.assertIn("report.html", text)
        self.assertIn("macOS only", text)


class TestRenderTty(unittest.TestCase):
    def test_multiline_evidence_is_indented_on_every_line(self):
        finding = Finding(
            severity="critical",
            title="/System/Volumes/Data is 93% full",
            evidence="39.0 GB free of 494.0 GB\nLargest: Library 90.5 GB / Parallels 53.7 GB",
            why="Low free space makes the system unstable",
            action_cmd="du -sh /System/Volumes/Data/* | sort -rh | head -20",
            action_expect="Lists the top-level directories by size",
        )
        output = _render_tty([finding])
        lines = output.splitlines()
        self.assertIn("    39.0 GB free of 494.0 GB", lines)
        self.assertIn("    Largest: Library 90.5 GB / Parallels 53.7 GB", lines)
        # evidence appears between the title and the action command
        title_idx = lines.index("[CRITICAL] /System/Volumes/Data is 93% full")
        cmd_idx = lines.index("    du -sh /System/Volumes/Data/* | sort -rh | head -20")
        evidence_idx = lines.index("    39.0 GB free of 494.0 GB")
        self.assertTrue(title_idx < evidence_idx < cmd_idx)

    def test_empty_evidence_renders_without_blank_line(self):
        finding = Finding(
            severity="info",
            title="Some finding",
            evidence="",
            why="Reason",
            action_cmd="echo hi",
            action_expect="Something happens",
        )
        output = _render_tty([finding])
        lines = output.splitlines()
        self.assertEqual(
            lines,
            [
                "[INFO] Some finding",
                "    echo hi",
                "    -> Something happens",
            ],
        )
        self.assertNotIn("", lines)


if __name__ == "__main__":
    unittest.main()
