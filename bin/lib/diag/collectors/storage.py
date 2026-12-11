"""Collects storage information from df / tmutil / du. Makes no judgements."""

import os
import re
from typing import Any, Dict, List

from ..budget import Budget
from ..runner import run

KB = 1024
GB = 1024 ** 3
DF_ROW_RE = re.compile(
    r"^(\S+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)%\s+\S+\s+\S+\s+\S+\s+(/.*)$"
)
DU_ROW_RE = re.compile(r"^(\d+)\t(.+)$")

# Amendment (drill-down): du -k -d 2 on $HOME stops at ~/Library. The real
# culprits (e.g. Library/Developer/Xcode/iOS DeviceSupport) live 3 levels
# deeper. Deepening the global du is too slow (measured: -d 4 on ~ still
# hadn't finished after 280s), so instead we run a second, targeted
# du -k -d 3 against only the largest first-pass directories (measured:
# du -k -d 3 ~/Library took 39.2s, well inside the per-target budget below).
# This constant caps how many of those we drill into.
DRILL_DOWN_COUNT = 6
DRILL_DOWN_MIN_BYTES = 5 * GB
DRILL_DOWN_DEPTH = "3"
DRILL_DOWN_TIMEOUT_SECONDS = 60.0
DIRS_KEEP = 200


def parse_df(text):
    # type: (str) -> Dict[str, Any]
    """Parse `df -k` output, converting 1024-byte blocks to bytes."""
    result = {"volumes": [], "error": None}  # type: Dict[str, Any]
    volumes = []  # type: List[Dict[str, Any]]

    for line in text.splitlines():
        m = DF_ROW_RE.match(line.rstrip())
        if not m:
            continue
        volumes.append(
            {
                "filesystem": m.group(1),
                "total_bytes": int(m.group(2)) * KB,
                "used_bytes": int(m.group(3)) * KB,
                "available_bytes": int(m.group(4)) * KB,
                "capacity_percent": int(m.group(5)),
                "mounted_on": m.group(6).strip(),
            }
        )

    if not volumes:
        result["error"] = "could not parse any volume rows from df"
        return result

    result["volumes"] = volumes
    return result


def parse_snapshots(text):
    # type: (str) -> Dict[str, Any]
    """Extract snapshot names from `tmutil listlocalsnapshots` output.

    Having zero snapshots is the normal state, not an error.
    com.apple.os.update-* are temporary snapshots made by system updates, not
    Time Machine snapshots, so they are excluded (telling the user to remove
    them with `tmutil deletelocalsnapshots` would be wrong).
    """
    snapshots = [
        line.strip()
        for line in text.splitlines()
        if line.strip().startswith("com.apple.TimeMachine.")
    ]
    return {"snapshots": snapshots, "error": None}


def parse_du(text):
    # type: (str) -> Dict[str, Any]
    """Parse `du -k` output and return it sorted by size, largest first.

    Unreadable lines (permission errors and the like) are normal, so
    malformed lines are simply skipped rather than treated as an error.
    """
    dirs = []  # type: List[Dict[str, Any]]
    for line in text.splitlines():
        m = DU_ROW_RE.match(line.rstrip())
        if not m:
            continue
        dirs.append({"path": m.group(2), "bytes": int(m.group(1)) * KB})
    dirs.sort(key=lambda d: d["bytes"], reverse=True)
    return {"dirs": dirs, "error": None}


def _is_descendant_of(path, ancestor):
    # type: (str, str) -> bool
    """Return whether path is a descendant of ancestor, on path-component boundaries.

    "/a/Lib" is not a descendant of "/a/Library" (a bare startswith would get
    this wrong). Same logic as the function of the same name in analyzer.py,
    duplicated here so collectors do not depend on the analyzer.
    """
    return path.startswith(ancestor + os.path.sep)


def _pick_drill_down_targets(dirs, home):
    # type: (List[Dict[str, Any]], str) -> List[str]
    """Pick the largest first-pass directories to drill into.

    The home directory itself (the parent total du always prints) is excluded.

    du -d 2 prints rows for both depth 1 and depth 2, so a large parent
    (e.g. Parallels) and its child (e.g. Parallels/Windows 11.pvm) can both
    rank near the top. Drilling into the child yields nothing beyond what the
    parent's second-pass scan already covers, so descendants of an
    already-picked target are skipped and the slot goes to another large
    directory instead.
    """
    home_rstripped = home.rstrip("/")
    targets = []  # type: List[str]
    for d in dirs:
        if len(targets) >= DRILL_DOWN_COUNT:
            break
        path_rstripped = d["path"].rstrip("/")
        if path_rstripped == home_rstripped:
            continue
        if d["bytes"] < DRILL_DOWN_MIN_BYTES:
            continue
        if any(_is_descendant_of(path_rstripped, t.rstrip("/")) for t in targets):
            continue
        targets.append(d["path"])
    return targets


def _merge_dirs(first_pass, second_pass_batches):
    # type: (List[Dict[str, Any]], List[List[Dict[str, Any]]]) -> List[Dict[str, Any]]
    """Merge first- and second-pass results, de-duplicated by path, largest first.

    When a path appears in both, the later one wins (the second, deeper pass).
    """
    merged = {}  # type: Dict[str, Dict[str, Any]]
    for d in first_pass:
        merged[d["path"]] = d
    for batch in second_pass_batches:
        for d in batch:
            merged[d["path"]] = d
    result = list(merged.values())
    result.sort(key=lambda d: d["bytes"], reverse=True)
    return result


def collect(budget, home):
    # type: (Budget, str) -> Dict[str, Any]
    """Run df / tmutil / du. du uses most of the time budget."""
    out = {
        "volumes": [],
        "snapshots": [],
        "dirs": [],
        "deep_scanned": [],
        "df_error": None,
        "snapshot_error": None,
        "du_error": None,
        "du_truncated": False,
    }  # type: Dict[str, Any]

    df_res = run(["df", "-k"], timeout=budget.allot(10.0))
    if df_res.ok:
        parsed = parse_df(df_res.stdout)
        out["volumes"] = parsed["volumes"]
        out["df_error"] = parsed["error"]
    else:
        out["df_error"] = df_res.error

    snap_res = run(["tmutil", "listlocalsnapshots", "/"], timeout=budget.allot(10.0))
    if snap_res.ok:
        parsed = parse_snapshots(snap_res.stdout)
        out["snapshots"] = parsed["snapshots"]
    else:
        out["snapshot_error"] = snap_res.error

    du_budget = budget.allot(300.0)
    du_res = run(["du", "-k", "-d", "2", home], timeout=du_budget)
    # du exits nonzero on permission errors, but its stdout is usually still valid
    first_pass_dirs = []  # type: List[Dict[str, Any]]
    if du_res.stdout:
        parsed = parse_du(du_res.stdout)
        first_pass_dirs = parsed["dirs"]
        out["dirs"] = first_pass_dirs[:DIRS_KEEP]
    if du_res.timed_out:
        out["du_truncated"] = True
        out["du_error"] = "scan cut short after %.0f s" % du_budget
    elif not du_res.ok and not du_res.stdout:
        out["du_error"] = du_res.error

    # Second pass: drill deeper into only the large directories found in the
    # first pass. Scanning everything deeper would exhaust the time budget.
    targets = _pick_drill_down_targets(first_pass_dirs, home)
    second_pass_batches = []  # type: List[List[Dict[str, Any]]]
    deep_scanned = []  # type: List[str]
    for target in targets:
        drill_timeout = budget.allot(DRILL_DOWN_TIMEOUT_SECONDS)
        if drill_timeout <= 0:
            break
        drill_res = run(["du", "-k", "-d", DRILL_DOWN_DEPTH, target], timeout=drill_timeout)
        if drill_res.stdout:
            parsed = parse_du(drill_res.stdout)
            second_pass_batches.append(parsed["dirs"])
            deep_scanned.append(target)
        # A timeout here is not a failure: the first-pass data is kept.

    if second_pass_batches:
        merged = _merge_dirs(first_pass_dirs, second_pass_batches)
        out["dirs"] = merged[:DIRS_KEEP]
    out["deep_scanned"] = deep_scanned

    return out
