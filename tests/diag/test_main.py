import unittest
from diag.__main__ import _render_tty, parse_args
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


class TestRenderTty(unittest.TestCase):
    def test_multiline_evidence_is_indented_on_every_line(self):
        finding = Finding(
            severity="critical",
            title="/System/Volumes/Data の使用率が 93% です",
            evidence="空き 39.0 GB / 全体 494.0 GB\n主な内訳: Library 90.5 GB / Parallels 53.7 GB",
            why="空き容量が少ないと不安定になります",
            action_cmd="du -sh /System/Volumes/Data/* | sort -rh | head -20",
            action_expect="直下のディレクトリを容量順に表示します",
        )
        output = _render_tty([finding])
        lines = output.splitlines()
        self.assertIn("    空き 39.0 GB / 全体 494.0 GB", lines)
        self.assertIn("    主な内訳: Library 90.5 GB / Parallels 53.7 GB", lines)
        # evidence appears between the title and the action command
        title_idx = lines.index("[CRITICAL] /System/Volumes/Data の使用率が 93% です")
        cmd_idx = lines.index("    du -sh /System/Volumes/Data/* | sort -rh | head -20")
        evidence_idx = lines.index("    空き 39.0 GB / 全体 494.0 GB")
        self.assertTrue(title_idx < evidence_idx < cmd_idx)

    def test_empty_evidence_renders_without_blank_line(self):
        finding = Finding(
            severity="info",
            title="何かの所見",
            evidence="",
            why="理由",
            action_cmd="echo hi",
            action_expect="何か起きます",
        )
        output = _render_tty([finding])
        lines = output.splitlines()
        self.assertEqual(
            lines,
            [
                "[INFO] 何かの所見",
                "    echo hi",
                "    -> 何か起きます",
            ],
        )
        self.assertNotIn("", lines)


if __name__ == "__main__":
    unittest.main()
