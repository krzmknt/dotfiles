"""top から CPU 使用率を収集する。判定はしない。

ps の %CPU は起動以来の平均値で瞬間的な暴走を捉えられないため使わない。
top -l N の実測値を使う。
"""

import re
from typing import Any, Dict, List

from ..budget import Budget
from ..runner import run

LOAD_RE = re.compile(r"Load Avg:\s*([\d.]+),\s*([\d.]+),\s*([\d.]+)")
HEADER_RE = re.compile(r"^\s*PID\s+COMMAND\s+%CPU\s+MEM\s*$")
# PID / COMMAND (空白を含みうる) / %CPU / MEM の順。COMMAND は貪欲でなく後ろから決める
ROW_RE = re.compile(r"^(\d+)\s+(.+?)\s+([\d.]+)\s+(\S+)\s*$")


def parse_top(text):
    # type: (str) -> Dict[str, Any]
    """top の出力から最後のサンプルのプロセス表をパースする。"""
    result = {"processes": [], "error": None}  # type: Dict[str, Any]

    lines = text.splitlines()
    header_index = -1
    for i, line in enumerate(lines):
        if HEADER_RE.match(line):
            header_index = i  # 最後のヘッダを採用 (top -l 2 は 2 回出力する)

    if header_index < 0:
        result["error"] = "top のプロセス表ヘッダが見つかりませんでした"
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
        result["error"] = "top のプロセス行を読み取れませんでした"
        return result

    result["processes"] = processes
    return result


def parse_load_average(text):
    # type: (str) -> Dict[str, Any]
    """Load Avg 行から 1/5/15 分平均を取り出す。"""
    m = LOAD_RE.search(text)
    if not m:
        return {"load1": 0.0, "load5": 0.0, "load15": 0.0,
                "error": "Load Avg 行が見つかりませんでした"}
    return {
        "load1": float(m.group(1)),
        "load5": float(m.group(2)),
        "load15": float(m.group(3)),
        "error": None,
    }


def collect(budget, sample_seconds=60.0):
    # type: (Budget, float) -> Dict[str, Any]
    """top を 2 サンプル取得する。1 サンプル目は起動以来の平均なので捨てる。"""
    allotted = budget.allot(sample_seconds)
    if allotted <= 0:
        return {"processes": [], "load1": 0.0, "load5": 0.0, "load15": 0.0,
                "error": "時間予算を使い切りました"}

    # -l 2 で 2 回サンプルし、-s で間隔を指定する。
    # 2 回目が実測値になるため、間隔は allotted から余裕を引いた値にする。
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
