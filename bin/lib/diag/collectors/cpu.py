"""Collects CPU usage from top. Makes no judgements.

ps's %CPU is a lifetime average and misses short bursts, so it is not used.
The live values from `top -l N` are used instead.
"""

import re
from typing import Any, Dict, List

from ..budget import Budget
from ..runner import run

LOAD_RE = re.compile(r"Load Avg:\s*([\d.]+),\s*([\d.]+),\s*([\d.]+)")
HEADER_RE = re.compile(r"^\s*PID\s+COMMAND\s+%CPU\s+MEM\s*$")
# PID / COMMAND (may contain spaces) / %CPU / MEM. COMMAND is matched non-greedily so the trailing columns anchor it
ROW_RE = re.compile(r"^(\d+)\s+(.+?)\s+([\d.]+)\s+(\S+)\s*$")


def parse_top(text):
    # type: (str) -> Dict[str, Any]
    """Parse the process table of the last sample in top's output."""
    result = {"processes": [], "error": None}  # type: Dict[str, Any]

    lines = text.splitlines()
    header_index = -1
    for i, line in enumerate(lines):
        if HEADER_RE.match(line):
            header_index = i  # use the last header (top -l 2 prints two samples)

    if header_index < 0:
        result["error"] = "could not find the process table header in top output"
        return result

    processes = []  # type: List[Dict[str, Any]]
    for line in lines[header_index + 1:]:
        if not line.strip():
            continue
        m = ROW_RE.match(line)
        if not m:
            continue
        processes.append(
            {
                "pid": int(m.group(1)),
                "command": m.group(2).strip(),
                "cpu_percent": float(m.group(3)),
                "mem": m.group(4),
            }
        )

    if not processes:
        result["error"] = "could not parse any process rows from top"
        return result

    result["processes"] = processes
    return result


def parse_load_average(text):
    # type: (str) -> Dict[str, Any]
    """Extract the 1/5/15-minute averages from the Load Avg line."""
    m = LOAD_RE.search(text)
    if not m:
        return {"load1": 0.0, "load5": 0.0, "load15": 0.0,
                "error": "could not find the Load Avg line"}
    return {
        "load1": float(m.group(1)),
        "load5": float(m.group(2)),
        "load15": float(m.group(3)),
        "error": None,
    }


def collect(budget, sample_seconds=60.0):
    # type: (Budget, float) -> Dict[str, Any]
    """Take two samples with top. The first is a since-boot average and is discarded."""
    allotted = budget.allot(sample_seconds)
    if allotted <= 0:
        return {"processes": [], "load1": 0.0, "load5": 0.0, "load15": 0.0,
                "error": "time budget exhausted"}

    # -l 2 takes two samples and -s sets the interval between them.
    # The second sample is the live measurement, so the interval is the
    # allotted time minus some headroom.
    interval = max(1, int(allotted) - 5)
    res = run(
        ["top", "-l", "2", "-s", str(interval), "-n", "20",
         "-stats", "pid,command,cpu,mem", "-o", "cpu"],
        timeout=allotted,
    )
    if not res.ok:
        return {"processes": [], "load1": 0.0, "load5": 0.0, "load15": 0.0,
                "error": res.error}

    parsed = parse_top(res.stdout)
    load = parse_load_average(res.stdout)
    parsed["load1"] = load["load1"]
    parsed["load5"] = load["load5"]
    parsed["load15"] = load["load15"]
    return parsed
