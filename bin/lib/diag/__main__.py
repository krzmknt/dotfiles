"""Entry point for diag.

Runs each phase in order. If the time budget runs out, the remaining phases
are skipped and the overrun itself is reported as the top finding.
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
    ("Quick snapshot", "memory"),
    ("CPU sampling", "cpu"),
    ("Thermal and power", "thermal"),
    ("Background agents", "agents"),
    ("Storage scan", "storage"),
]

EPILOG = """\
By default diag runs a full diagnosis (up to %d seconds), writes a
self-contained HTML report to ~/.cache/diag/report.html (override the
directory with DIAG_CACHE_ROOT) and opens it in the default browser.
Progress is printed to stderr. diag never kills processes or deletes
files; it only suggests commands. macOS only.
""" % int(TOTAL_BUDGET_SECONDS)


def parse_args(argv):
    # type: (List[str]) -> argparse.Namespace
    parser = argparse.ArgumentParser(
        prog="diag",
        description="Diagnose what is slowing this Mac down and show a report.",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--show",
        action="store_true",
        help="open the cached report from the last run without re-diagnosing",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="print the findings and raw data as JSON to stdout",
    )
    parser.add_argument(
        "--tty",
        action="store_true",
        help="print a summary of the findings to the terminal",
    )
    return parser.parse_args(argv)


def _progress(message):
    # type: (str) -> None
    """Progress goes to stderr; stdout is reserved for --json output."""
    sys.stderr.write(message + "\n")
    sys.stderr.flush()


def _error(message):
    # type: (str) -> None
    sys.stderr.write("diag: error: %s\n" % message)
    sys.stderr.flush()


def _is_macos():
    # type: () -> bool
    return sys.platform == "darwin"


def _open(path):
    # type: (str) -> bool
    """Open path with macOS `open`. Returns False (after reporting) on failure."""
    try:
        proc = subprocess.run(["open", path])
    except OSError as exc:
        _error("could not run `open`: %s" % exc)
        return False
    if proc.returncode != 0:
        _error("`open` exited with status %d for %s" % (proc.returncode, path))
        return False
    return True


def run_diagnosis(budget, home, progress):
    # type: (Budget, str, Callable[[str], None]) -> Dict[str, Any]
    """Run every phase. Once the budget is exceeded, skip the rest."""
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
            progress("[%d/%d] %s ... skipped (time budget exceeded)" % (index, total, label))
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
            "[%d/%d] %s done (%.1f s)" % (index, total, label, budget.elapsed() - started)
        )

    if budget.exceeded():
        data["budget_exceeded"] = True
        if data["stalled_phase"] is None:
            data["stalled_phase"] = PHASES[-1][1]

    return data


def _render_tty(findings):
    # type: (List[Finding]) -> str
    if not findings:
        return "No problems found."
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

    if not _is_macos():
        _error("diag only supports macOS (detected platform: %s)" % sys.platform)
        return 2

    cache = Cache(os.environ.get("DIAG_CACHE_ROOT") or default_root())

    if args.show:
        if not cache.has_report():
            _error("no cached report found. Run diag first.")
            return 1
        return 0 if _open(cache.report_path()) else 1

    try:
        budget = Budget(TOTAL_BUDGET_SECONDS)
        home = os.path.expanduser("~")
        data = run_diagnosis(budget, home, _progress)
    except KeyboardInterrupt:
        _error("interrupted; no report was written")
        return 130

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

    if not _open(path):
        _progress("The report was written to: %s" % path)
        return 1
    _progress("Opened report: %s" % path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
