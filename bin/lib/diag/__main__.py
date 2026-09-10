"""diag のエントリポイント。

フェーズを順に実行し、時間予算を超えたら打ち切って
その事実自体を最上位の所見として報告する。
"""

import argparse
import datetime
import os
import subprocess
import sys
from typing import Any, Callable, Dict, List

from . import analyzer, report
from .budget import TOTAL_BUDGET_SECONDS, Budget
from .cache import Cache, default_root
from .collectors import agents, cpu, memory, storage, thermal
from .models import Finding

PHASES = [
    ("即時収集", "memory"),
    ("CPU サンプリング", "cpu"),
    ("熱・電力", "thermal"),
    ("常駐エージェント", "agents"),
    ("ストレージ走査", "storage"),
]


def parse_args(argv):
    # type: (List[str]) -> argparse.Namespace
    parser = argparse.ArgumentParser(
        prog="diag", description="mac の性能劣化要因を診断してレポートを表示します"
    )
    parser.add_argument(
        "--show", action="store_true", help="再診断せずキャッシュのレポートを開く"
    )
    parser.add_argument(
        "--json", action="store_true", help="診断結果を JSON で標準出力へ"
    )
    parser.add_argument(
        "--tty", action="store_true", help="診断結果の要約をターミナルへ出力"
    )
    return parser.parse_args(argv)


def _progress(message):
    # type: (str) -> None
    """進捗は stderr へ。stdout は --json の出力に使う。"""
    sys.stderr.write(message + "\n")
    sys.stderr.flush()


def run_diagnosis(budget, home, progress):
    # type: (Budget, str, Callable[[str], None]) -> Dict[str, Any]
    """全フェーズを実行する。予算超過時は残りを飛ばして打ち切る。"""
    data = {
        "cpu": {},
        "memory": {},
        "storage": {},
        "thermal": {},
        "agents": {},
        "budget_exceeded": False,
        "stalled_phase": None,
    }  # type: Dict[str, Any]

    total = len(PHASES)
    for index, (label, key) in enumerate(PHASES, start=1):
        if budget.exceeded():
            data["budget_exceeded"] = True
            data["stalled_phase"] = key
            progress("[%d/%d] %s ... 予算超過のため打ち切り" % (index, total, label))
            continue

        progress("[%d/%d] %s ..." % (index, total, label))
        started = budget.elapsed()
        if key == "memory":
            data["memory"] = memory.collect(budget)
        elif key == "cpu":
            data["cpu"] = cpu.collect(budget)
        elif key == "thermal":
            data["thermal"] = thermal.collect(budget)
        elif key == "agents":
            data["agents"] = agents.collect(budget)
        elif key == "storage":
            data["storage"] = storage.collect(budget, home)
        progress(
            "[%d/%d] %s 完了 (%.1f 秒)" % (index, total, label, budget.elapsed() - started)
        )

    if budget.exceeded():
        data["budget_exceeded"] = True
        if data["stalled_phase"] is None:
            data["stalled_phase"] = PHASES[-1][1]

    return data


def _render_tty(findings):
    # type: (List[Finding]) -> str
    if not findings:
        return "問題は見つかりませんでした。"
    lines = []
    for f in findings:
        lines.append("[%s] %s" % (f.severity.upper(), f.title))
        if f.evidence:
            for evidence_line in f.evidence.splitlines():
                lines.append("    %s" % evidence_line)
        lines.append("    %s" % f.action_cmd)
        lines.append("    -> %s" % f.action_expect)
    return "\n".join(lines)


def main(argv):
    # type: (List[str]) -> int
    args = parse_args(argv)
    cache = Cache(os.environ.get("DIAG_CACHE_ROOT") or default_root())

    if args.show:
        if not cache.has_report():
            sys.stderr.write(
                "キャッシュされたレポートがありません。"
                "まず diag を実行してください。\n"
            )
            return 1
        subprocess.run(["open", cache.report_path()])
        return 0

    budget = Budget(TOTAL_BUDGET_SECONDS)
    home = os.path.expanduser("~")
    data = run_diagnosis(budget, home, _progress)
    findings = analyzer.analyze(data, home=home)
    generated_at = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    html = report.render(findings, data, generated_at)
    path = cache.write_report(html)

    if args.json:
        import json as json_mod

        payload = {
            "generated_at": generated_at,
            "findings": [f.__dict__ for f in findings],
            "data": data,
        }
        cache.write_json(payload)
        sys.stdout.write(json_mod.dumps(payload, ensure_ascii=False, indent=2) + "\n")
        return 0

    if args.tty:
        sys.stdout.write(_render_tty(findings) + "\n")
        return 0

    subprocess.run(["open", path])
    _progress("レポートを開きました: %s" % path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
