"""launchctl から常駐サービスの状態を収集する。判定はしない。"""

from typing import Any, Dict, List

from ..budget import Budget
from ..runner import run


def parse_launchctl_list(text):
    # type: (str) -> Dict[str, Any]
    """launchctl list の TSV 出力をパースする。

    PID 欄の "-" は「起動していない」を意味し、None に変換する。
    Status が 0 以外のものは異常終了として failing に集める。
    """
    result = {"services": [], "failing": [], "error": None}  # type: Dict[str, Any]
    services = []  # type: List[Dict[str, Any]]

    for line in text.splitlines():
        parts = line.rstrip("\n").split("\t")
        if len(parts) != 3:
            continue
        pid_s, status_s, label = parts
        if pid_s == "PID":
            continue
        try:
            status = int(status_s)
        except ValueError:
            continue
        pid = None
        if pid_s != "-":
            try:
                pid = int(pid_s)
            except ValueError:
                pid = None
        services.append({"pid": pid, "status": status, "label": label})

    if not services:
        result["error"] = "launchctl のサービス行を読み取れませんでした"
        return result

    result["services"] = services
    result["failing"] = [s for s in services if s["status"] != 0]
    return result


def collect(budget):
    # type: (Budget) -> Dict[str, Any]
    """launchctl list を実行する。"""
    res = run(["launchctl", "list"], timeout=budget.allot(15.0))
    if not res.ok:
        return {"services": [], "failing": [], "error": res.error}
    return parse_launchctl_list(res.stdout)
