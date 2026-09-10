"""df / tmutil / du からストレージ情報を収集する。判定はしない。"""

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


def _is_descendant_of(path, ancestor):
    # type: (str, str) -> bool
    """path が ancestor の子孫かどうかをパス構成要素の境界で判定する。

    "/a/Lib" は "/a/Library" の子孫ではない (bare startswith だと誤判定する)。
    analyzer.py の同名関数と同じロジック
    (collector からは analyzer に依存させないためここに複製している)。
    """
    return path.startswith(ancestor + os.path.sep)


def _pick_drill_down_targets(dirs, home):
    # type: (List[Dict[str, Any]], str) -> List[str]
    """1 パス目の結果から、深掘りする上位ディレクトリを選ぶ。

    ホームディレクトリ自身 (du が必ず出す親合計) は除外する。

    du -d 2 は深さ 1 と深さ 2 の両方の行を出力するため、大きい親ディレクトリ
    (例: Parallels) とその子 (例: Parallels/Windows 11.pvm) が両方とも
    上位に来ることがある。子を深掘りしても親の 2 パス目スキャンに
    含まれる内容以上のものは得られないので、既に選んだターゲットの子孫は
    スキップし、その分の枠を別の大きいディレクトリに回す。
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
    """1 パス目と 2 パス目の結果をパスで重複排除しつつマージし、サイズ降順で返す。

    同じパスが両方に現れた場合は後勝ち (2 パス目、より深い計測を優先) とする。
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
    """df / tmutil / du を実行する。du は時間予算の大半を使う。"""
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
    # du は権限エラーで終了コードが非ゼロになるが、stdout は有効なことが多い
    first_pass_dirs = []  # type: List[Dict[str, Any]]
    if du_res.stdout:
        parsed = parse_du(du_res.stdout)
        first_pass_dirs = parsed["dirs"]
        out["dirs"] = first_pass_dirs[:DIRS_KEEP]
    if du_res.timed_out:
        out["du_truncated"] = True
        out["du_error"] = "計測を打ち切りました (%.0f 秒)" % du_budget
    elif not du_res.ok and not du_res.stdout:
        out["du_error"] = du_res.error

    # 2 パス目: 1 パス目で見えた大きいディレクトリだけをさらに深く掘る。
    # 全体を深くすると時間予算を使い切ってしまうため、対象を絞る。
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
        # タイムアウトしても 1 パス目のデータは残すので、失敗として扱わない。

    if second_pass_batches:
        merged = _merge_dirs(first_pass_dirs, second_pass_batches)
        out["dirs"] = merged[:DIRS_KEEP]
    out["deep_scanned"] = deep_scanned

    return out
