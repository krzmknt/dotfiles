"""df / tmutil / du からストレージ情報を収集する。判定はしない。"""

import os
import re
from typing import Any, Dict, List

from ..budget import Budget
from ..runner import run

KB = 1024
DF_ROW_RE = re.compile(
    r"^(\S+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)%\s+\S+\s+\S+\s+\S+\s+(/.*)$"
)
DU_ROW_RE = re.compile(r"^(\d+)\t(.+)$")


def parse_df(text):
    # type: (str) -> Dict[str, Any]
    """df -k の出力をパースする。1024 ブロック単位をバイトに変換する。"""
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
        result["error"] = "df のボリューム行を読み取れませんでした"
        return result

    result["volumes"] = volumes
    return result


def parse_snapshots(text):
    # type: (str) -> Dict[str, Any]
    """tmutil listlocalsnapshots の出力からスナップショット名を取り出す。

    スナップショットが 0 件なのは正常状態であってエラーではない。
    com.apple.os.update-* はシステムアップデート用の一時スナップショットであり、
    TimeMachine のスナップショットとは別物なので除外する
    (これを tmutil deletelocalsnapshots で消せと案内するのは誤り)。
    """
    snapshots = [
        line.strip()
        for line in text.splitlines()
        if line.strip().startswith("com.apple.TimeMachine.")
    ]
    return {"snapshots": snapshots, "error": None}


def parse_du(text):
    # type: (str) -> Dict[str, Any]
    """du -k の出力をパースし、サイズ降順で返す。

    権限エラー等で読めない行が混ざるのは通常なので、
    不正な行はスキップするだけでエラーにしない。
    """
    dirs = []  # type: List[Dict[str, Any]]
    for line in text.splitlines():
        m = DU_ROW_RE.match(line.rstrip())
        if not m:
            continue
        dirs.append({"path": m.group(2), "bytes": int(m.group(1)) * KB})
    dirs.sort(key=lambda d: d["bytes"], reverse=True)
    return {"dirs": dirs, "error": None}


def collect(budget, home):
    # type: (Budget, str) -> Dict[str, Any]
    """df / tmutil / du を実行する。du は時間予算の大半を使う。"""
    out = {
        "volumes": [],
        "snapshots": [],
        "dirs": [],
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
    # du は権限エラーで終了コードが非ゼロになるが、stdout は有効なことが多い
    if du_res.stdout:
        parsed = parse_du(du_res.stdout)
        out["dirs"] = parsed["dirs"][:50]
    if du_res.timed_out:
        out["du_truncated"] = True
        out["du_error"] = "計測を打ち切りました (%.0f 秒)" % du_budget
    elif not du_res.ok and not du_res.stdout:
        out["du_error"] = du_res.error

    return out
