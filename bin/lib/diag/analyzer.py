"""収集データに閾値を当てて Finding を生成する。

閾値の知識を持つ唯一の場所。collector は判定しない。
このモジュールは文字列を組み立てるだけで、何も実行しない
(subprocess も kill も rm もしない)。
"""

import os
import shlex
from typing import Any, Dict, List, Optional

from .models import Finding, sort_findings

CPU_CRITICAL = 150.0
CPU_WARNING = 80.0
DISK_CRITICAL_PERCENT = 90
DISK_WARNING_PERCENT = 80
SWAPOUT_WARNING = 100000
DIR_WARNING_BYTES = 10 * 1024 ** 3
GB = float(1024 ** 3)
RECLAIMABLE_MIN_BYTES = 1 * 1024 ** 3
RECLAIMABLE_WARNING_BYTES = 5 * 1024 ** 3
VOLUME_EVIDENCE_MAX = 5

# reclaimable-space catalog: known locations where large size has a known,
# explainable cause and a standard, safe removal path. Paths are relative to
# home. Each entry names WHAT CREATED the directory (so the user does not
# have to reverse-engineer it themselves) and gives a concrete command to
# reclaim the space. Entries are only ever turned into findings when the
# measured size is >= RECLAIMABLE_MIN_BYTES (see _analyze_reclaimable) --
# e.g. DerivedData is normally a few KB and must never be flagged.
RECLAIMABLE_CATALOG = [
    {
        "rel_path": "Library/Developer/Xcode/iOS DeviceSupport",
        "cause": (
            "実機を Xcode に接続するたびに、その iOS バージョンのシンボルが"
            "保存されます。過去のバージョン分は再接続すれば再生成されるので"
            "削除してよいです"
        ),
        "cmd": "rm -rf %s",
        "regenerates": True,
    },
    {
        "rel_path": "Library/Developer/Xcode/watchOS DeviceSupport",
        "cause": (
            "実機の watchOS を Xcode に接続するたびに、そのバージョンの"
            "シンボルが保存されます。過去のバージョン分は再接続すれば"
            "再生成されるので削除してよいです"
        ),
        "cmd": "rm -rf %s",
        "regenerates": True,
    },
    {
        "rel_path": "Library/Developer/Xcode/DerivedData",
        "cause": "Xcode のビルド中間生成物です",
        "cmd": "rm -rf %s",
        "regenerates": True,
        "regen_note": "削除すると次回ビルドが遅くなるだけで、内容は再生成されます",
    },
    {
        "rel_path": "Library/Developer/Xcode/Archives",
        "cause": "Xcode の Organizer に残った過去のビルドアーカイブです",
        "cmd": "rm -rf %s",
        "regenerates": False,
        "regen_note": "配布済みのアーカイブは削除してよいですが、再生成はできません",
    },
    {
        "rel_path": "Library/Developer/CoreSimulator/Devices",
        "cause": (
            "iOS/watchOS シミュレータの各デバイス (ランタイムごと) の実体です。"
            "使わなくなったランタイムやデバイスが溜まると肥大化します。"
            "Xcode の 設定 > Platforms からランタイムごと削除するか、"
            "xcrun simctl delete <device-id> で個別のデバイスを削除できます"
        ),
        "cmd": "xcrun simctl delete unavailable",
        "regenerates": True,
        # Amendment (honesty fix): `simctl delete unavailable` only removes
        # devices whose runtime is no longer installed. On a machine where
        # every device's runtime is still installed (the common case), this
        # frees ZERO bytes even though the directory itself is huge. Do NOT
        # claim it frees the measured size -- state the actual, conditional
        # effect instead. See _analyze_reclaimable's overpromise guard,
        # which requires every catalog entry's expect text to be accurate.
        "expect_override": (
            "既にアンインストールしたランタイムに属すデバイスがあれば、"
            "その分だけ解放します。全てのランタイムが現役の場合は 0 バイトです。"
            "実際にどれだけ解放されるかは実行前には分かりません。"
            "特定のランタイムやデバイスを狙って消したい場合は、"
            "Xcode の 設定 > Platforms、または "
            "xcrun simctl delete <device-id> を使ってください"
        ),
    },
    {
        "rel_path": "Library/Caches",
        "cause": "各アプリのキャッシュです",
        "cmd": "rm -rf %s/*",
        "regenerates": True,
        "regen_note": "削除しても各アプリが必要に応じて再生成します",
    },
    {
        "rel_path": ".npm",
        "cause": "npm がパッケージ取得時に保存するダウンロードキャッシュです",
        "cmd": "npm cache clean --force",
        "regenerates": True,
        "regen_note": "削除しても次回インストール時に再取得されるだけです",
    },
    {
        "rel_path": "Library/Logs",
        "cause": "各アプリが書き出したログファイルです",
        "cmd": "rm -rf %s/*",
        "regenerates": True,
        "regen_note": "削除しても動作に影響なく、必要なログは再度書き出されます",
    },
]  # type: List[Dict[str, Any]]

# Amendment A4(b): launchctl list has hundreds of rows with nonzero status
# where the service is actually running (status -9 recorded from a previous
# sleep/wake kill is normal). Only report services that are NOT running, and
# never flood the report with more than this many findings.
AGENT_FINDING_LIMIT = 5

# Amendment A3: only these mount points are real, user-facing volumes.
# Everything else (devfs, CoreSimulator scratch, /private/var/folders temp
# mounts, etc.) is full by design and cannot be acted on.
_ALLOWED_MOUNT_PREFIXES = ("/System/Volumes/Data", "/Volumes/")


def _is_reportable_volume(vol):
    # type: (Dict[str, Any]) -> bool
    mounted_on = vol.get("mounted_on", "")
    filesystem = vol.get("filesystem", "")
    if filesystem == "devfs" or filesystem.startswith("map"):
        return False
    if mounted_on == "/":
        return True
    for prefix in _ALLOWED_MOUNT_PREFIXES:
        if mounted_on.startswith(prefix):
            return True
    return False


def _is_descendant_of(path, ancestor):
    # type: (str, str) -> bool
    """path が ancestor の子孫かどうかをパス構成要素の境界で判定する。

    "/Users/a/Lib" は "/Users/a/Library" の祖先ではない (bare startswith だと
    誤判定する)。
    """
    return path.startswith(ancestor + os.path.sep)


def _is_descendant_of_any(path, ancestors):
    # type: (str, List[str]) -> bool
    return any(_is_descendant_of(path, ancestor) for ancestor in ancestors)


def _analyze_budget(data, findings):
    # type: (Dict[str, Any], List[Finding]) -> None
    if not data.get("budget_exceeded"):
        return
    phase = data.get("stalled_phase") or "不明"
    findings.append(
        Finding(
            severity="critical",
            title="計測自体が 600 秒を超えました。これ自体がシステム異常の兆候です",
            evidence="停止フェーズ: %s" % phase,
            why=(
                "通常この診断は 600 秒以内に完了します。超過は、"
                "ディスク I/O の異常や launchd の不調でコマンドが応答していない"
                "可能性を示します。以降の結果は部分的です"
            ),
            action_cmd="sudo fs_usage -w -f filesys | head -50",
            action_expect=(
                "ファイルシステムへのアクセスをリアルタイムで表示します。"
                "特定プロセスが I/O を占有していれば、そこに繰り返し現れます"
            ),
        )
    )


def _analyze_cpu(data, findings):
    # type: (Dict[str, Any], List[Finding]) -> None
    for proc in data["cpu"].get("processes", []):
        command = proc["command"]
        cpu = proc["cpu_percent"]

        # Amendment A2: `top` is the measurement tool itself and appears in
        # its own output. It is never a finding.
        if command == "top":
            continue

        if cpu < CPU_WARNING:
            continue

        # Amendment A1: kernel_task is PID 0. It cannot be sampled or killed,
        # and high CPU there is macOS absorbing cycles for thermal control,
        # not a runaway process. Point at the real cause (heat) instead.
        if command == "kernel_task" or proc.get("pid") == 0:
            findings.append(
                Finding(
                    severity="warning",
                    title="kernel_task が CPU を %.1f%% 消費しています" % cpu,
                    evidence="PID %s / %.1f%%" % (proc.get("pid"), cpu),
                    why=(
                        "kernel_task はプロセスではなく、macOS が CPU が高温に"
                        "なったときに意図的に CPU サイクルを吸収するための仕組みです。"
                        "これは暴走プロセスではなく、発熱の症状です。"
                        "サンプリングも終了もできません (PID 0)"
                    ),
                    action_cmd="pmset -g therm",
                    action_expect=(
                        "現在の熱状態を表示します。対処は特定プロセスの終了ではなく、"
                        "通気口の清掃や冷却など、冷やすことです"
                    ),
                )
            )
            continue

        severity = "critical" if cpu >= CPU_CRITICAL else "warning"
        findings.append(
            Finding(
                severity=severity,
                title="%s が CPU を %.1f%% 消費しています" % (command, cpu),
                evidence="PID %d / %.1f%% / メモリ %s"
                % (proc["pid"], cpu, proc.get("mem", "不明")),
                why=(
                    "他のプロセスから CPU 時間を奪い、システム全体の応答を"
                    "遅くします。ファンの回転や発熱の原因にもなります"
                ),
                action_cmd="sample %d 10 -file /tmp/diag-sample-%d.txt"
                % (proc["pid"], proc["pid"]),
                action_expect=(
                    "10 秒間スタックを採取し /tmp に保存します。"
                    "プロセスを終了させずに、何をして CPU を使っているか"
                    "(ネットワーク待ち / ディスク I/O / 無限ループ) を確認できます。"
                    "終了させる場合は kill %d です" % proc["pid"]
                ),
            )
        )


def _analyze_memory(data, findings):
    # type: (Dict[str, Any], List[Finding]) -> None
    mem = data["memory"]
    if mem.get("swapouts", 0) > SWAPOUT_WARNING:
        findings.append(
            Finding(
                severity="warning",
                title="スワップアウトが %d 回発生しています" % mem["swapouts"],
                evidence="swapouts=%d / swapins=%d"
                % (mem["swapouts"], mem.get("swapins", 0)),
                why=(
                    "物理メモリが不足し、ディスクへの退避が起きています。"
                    "ディスクはメモリより桁違いに遅いため、体感速度が大きく落ちます"
                ),
                action_cmd="ps aux -m | head -10",
                action_expect=(
                    "メモリ使用量の多い順にプロセスを表示します。"
                    "不要なものを終了させると swap の発生が減ります"
                ),
            )
        )


def _du_command_for_mount(mounted_on):
    # type: (str) -> str
    """マウントポイントに対する du 提案コマンドを組み立てる。

    ルートボリューム (/) は特別扱いする。`mounted_on.rstrip("/")` は "/" を
    "" にしてしまい、`du -sh /*` (全ファイルシステム走査) を生成してしまう。
    これは /System や全マウント済みシミュレータイメージまで舐めるため、
    数分かかるうえ権限エラーで stderr が溢れる。ルートは深さ 1 に限定し、
    権限エラーは捨てる。
    """
    if mounted_on == "/":
        return "du -sh -d 1 / 2>/dev/null | sort -rh | head -20"
    quoted = shlex.quote(mounted_on.rstrip("/"))
    return "du -sh %s/* | sort -rh | head -20" % quoted


def _top_contributing_dirs(dirs, home):
    # type: (List[Dict[str, Any]], str) -> List[Dict[str, Any]]
    """home 配下の、home 自身を除いた最大サイズのディレクトリを返す。

    Amendment A4(a) と同じ理由でホームディレクトリ自身は除外する
    (du が必ず出す親合計であり、報告しても情報がない)。

    depth-3 drill-down により dirs には深い子孫まで含まれるため、
    大きい方から選ぶだけだと親 (Parallels) とその子孫
    (Parallels/Windows 11.pvm) が同じバイト数を二重に数えて別枠を占有して
    しまう。dir findings と同じ _is_descendant_of_any による祖先抑制を
    適用し、既に選んだディレクトリの子孫は候補から除く。
    """
    home_rstripped = home.rstrip("/")
    home_prefix = home_rstripped + os.path.sep
    candidates = [
        d for d in dirs
        if d["path"].rstrip("/") != home_rstripped and d["path"].startswith(home_prefix)
    ]
    candidates = sorted(candidates, key=lambda d: d["bytes"], reverse=True)

    picked = []  # type: List[Dict[str, Any]]
    picked_paths = []  # type: List[str]
    for d in candidates:
        if len(picked) >= VOLUME_EVIDENCE_MAX:
            break
        path_rstripped = d["path"].rstrip("/")
        if _is_descendant_of_any(path_rstripped, picked_paths):
            continue
        picked.append(d)
        picked_paths.append(path_rstripped)
    return picked


def _format_volume_evidence(vol, dirs, home):
    # type: (Dict[str, Any], List[Dict[str, Any]], str) -> str
    """ボリュームの使用率所見の evidence を、内訳付きで組み立てる。

    「92% です」だけでは何が容量を占有しているか分からないというユーザー
    フィードバックを受け、収集済みの dirs から寄与の大きい順に数件を
    埋め込み、所見単体で原因の見当がつくようにする。
    """
    lines = [
        "空き %.1f GB / 全体 %.1f GB"
        % (vol["available_bytes"] / GB, vol["total_bytes"] / GB)
    ]
    top_dirs = _top_contributing_dirs(dirs, home)
    if top_dirs:
        breakdown = " / ".join(
            "%s %.1f GB" % (os.path.basename(d["path"].rstrip("/")), d["bytes"] / GB)
            for d in top_dirs
        )
        lines.append("主な内訳: %s" % breakdown)
    return "\n".join(lines)


def _analyze_storage(data, findings, home):
    # type: (Dict[str, Any], List[Finding], str) -> None
    storage = data["storage"]
    dirs = storage.get("dirs", [])

    for vol in storage.get("volumes", []):
        # Amendment A3: skip pseudo/ephemeral filesystems that are full by
        # design and cannot be acted on (devfs, CoreSimulator, temp mounts).
        if not _is_reportable_volume(vol):
            continue

        pct = vol["capacity_percent"]
        if pct < DISK_WARNING_PERCENT:
            continue
        severity = "critical" if pct >= DISK_CRITICAL_PERCENT else "warning"
        findings.append(
            Finding(
                severity=severity,
                title="%s の使用率が %d%% です" % (vol["mounted_on"], pct),
                evidence=_format_volume_evidence(vol, dirs, home),
                why=(
                    "空き容量が少ないと、仮想メモリの退避先やアプリの一時ファイルが"
                    "確保できず、動作が不安定になったり極端に遅くなります"
                ),
                action_cmd=_du_command_for_mount(vol["mounted_on"]),
                action_expect=(
                    "直下のディレクトリを容量順に表示します。"
                    "どこが容量を食っているか特定できます"
                ),
            )
        )

    for snap in storage.get("snapshots", []):
        stamp = snap.replace("com.apple.TimeMachine.", "").replace(".local", "")
        findings.append(
            Finding(
                severity="warning",
                title="Time Machine のローカルスナップショットが存在します",
                evidence=snap,
                why=(
                    "ローカルスナップショットはディスク容量を占有します。"
                    "空き容量が逼迫している場合、削除で大きく回復することがあります"
                ),
                action_cmd="sudo tmutil deletelocalsnapshots %s" % stamp,
                action_expect=(
                    "このスナップショット 1 件を削除し、占有していた容量を解放します。"
                    "外部ディスクへの Time Machine バックアップには影響しません"
                ),
            )
        )

    home_rstripped = home.rstrip("/")
    catalog_paths = set(
        os.path.join(home, entry["rel_path"]).rstrip("/")
        for entry in RECLAIMABLE_CATALOG
    )
    reported = 0
    emitted_paths = []  # type: List[str]
    for d in storage.get("dirs", []):
        if reported >= 5:
            break
        # Amendment A4(a): du always emits the parent total as its own
        # largest entry. Reporting the home directory itself is true but
        # useless, and it crowds out the real offenders.
        if d["path"].rstrip("/") == home_rstripped:
            continue
        if d["bytes"] < DIR_WARNING_BYTES:
            continue
        # A path already covered by the reclaimable catalog gets a more
        # specific finding (cause + concrete removal command) from
        # _analyze_reclaimable. Reporting it again here with a generic
        # "look inside it yourself" du command would just duplicate and
        # dilute that more useful finding.
        if d["path"].rstrip("/") in catalog_paths:
            continue
        # du -d 2 emits both depth levels, so a child directory's total is
        # already included in its parent's total. Once a parent has been
        # reported, skip any descendant of it to avoid restating the same
        # bytes twice. Use a component-boundary check (not bare startswith)
        # so "/Users/a/Lib" is not treated as an ancestor of
        # "/Users/a/Library".
        path_rstripped = d["path"].rstrip("/")
        if _is_descendant_of_any(path_rstripped, emitted_paths):
            continue
        findings.append(
            Finding(
                severity="info",
                title="%s が %.1f GB を占有しています" % (d["path"], d["bytes"] / GB),
                evidence="%.1f GB" % (d["bytes"] / GB),
                why="大容量ディレクトリは空き容量逼迫の主因になります",
                action_cmd="du -sh %s/* | sort -rh | head -20" % shlex.quote(d["path"]),
                action_expect=(
                    "このディレクトリの内訳を容量順に表示します。"
                    "削除してよいものを判断する材料になります"
                ),
            )
        )
        emitted_paths.append(path_rstripped)
        reported += 1


def _build_reclaimable_cmd(entry, abs_path):
    # type: (Dict[str, Any], str) -> str
    """カタログエントリの削除コマンドを組み立てる。

    パスを引数に取るテンプレート ("rm -rf %s" など) は shlex.quote した
    絶対パスを埋め込む。ツール自身のコマンド (npm cache clean --force など)
    は引数を取らないのでそのまま返す。
    """
    if "%s" in entry["cmd"]:
        return entry["cmd"] % shlex.quote(abs_path)
    return entry["cmd"]


def _analyze_reclaimable(data, findings, home):
    # type: (Dict[str, Any], List[Finding], str) -> None
    """既知の「肥大化しやすい場所」カタログと照合し、削除候補を報告する。

    Amendment (reclaimable catalog): "/System/Volumes/Data の使用率が
    92% です" だけではユーザーは何が原因でどう減らせるか分からない、
    というフィードバックへの対応。何が作ったのか (原因) と、
    どう消せば良いか (対処) をあわせて示す。

    DerivedData のようにカタログには載っているが実際にはほぼ空
    (数十 KB) のエントリまで所見にしてしまうと騒音になるだけなので、
    実測サイズが RECLAIMABLE_MIN_BYTES 以上のものだけを対象にする。
    """
    storage = data["storage"]
    sizes = {}  # type: Dict[str, int]
    for d in storage.get("dirs", []):
        sizes[d["path"].rstrip("/")] = d["bytes"]

    for entry in RECLAIMABLE_CATALOG:
        abs_path = os.path.join(home, entry["rel_path"])
        size_bytes = sizes.get(abs_path.rstrip("/"))
        if size_bytes is None or size_bytes < RECLAIMABLE_MIN_BYTES:
            continue

        size_gb = size_bytes / GB
        severity = "warning" if size_bytes >= RECLAIMABLE_WARNING_BYTES else "info"
        # Amendment (honesty fix): most catalog commands (rm -rf on the
        # directory itself, or a tool's own "clean everything" command)
        # really do free ~the full measured size, so the default text
        # claims that. But a command like `simctl delete unavailable` only
        # removes a conditional subset and may free nothing at all -- for
        # those, the entry supplies expect_override and we must use it
        # verbatim instead of promising the measured size.
        expect_override = entry.get("expect_override")
        if expect_override:
            expect = expect_override
        else:
            regen_note = entry.get("regen_note")
            if regen_note:
                expect = "%.1f GB を解放します。%s" % (size_gb, regen_note)
            elif entry.get("regenerates"):
                expect = "%.1f GB を解放します。中身は必要に応じて再生成されます" % size_gb
            else:
                expect = "%.1f GB を解放します" % size_gb

        findings.append(
            Finding(
                severity=severity,
                title="%s が %.1f GB を占有しています" % (abs_path, size_gb),
                # evidence: the size is already in the title, so restating it
                # here ("6.1 GB (/path)") would tell the user nothing new.
                # What they actually need -- what created this directory --
                # is the catalog's cause text, so surface it here.
                evidence=entry["cause"],
                why=entry["cause"],
                action_cmd=_build_reclaimable_cmd(entry, abs_path),
                action_expect=expect,
            )
        )


def _analyze_thermal(data, findings):
    # type: (Dict[str, Any], List[Finding]) -> None
    thermal = data["thermal"]
    limit = thermal.get("cpu_speed_limit", 100)
    if limit >= 100:
        return
    findings.append(
        Finding(
            severity="critical",
            title="CPU が %d%% に制限されています (サーマルスロットリング)" % limit,
            evidence="CPU_Speed_Limit = %d" % limit,
            why=(
                "熱によって CPU の動作速度が意図的に落とされています。"
                "この状態では何をしても遅く、他の対処の効果も見えにくくなります"
            ),
            action_cmd="pmset -g therm",
            action_expect=(
                "現在の熱状態を表示します。通気口の清掃、高負荷プロセスの終了、"
                "涼しい場所への移動で回復します"
            ),
        )
    )


def _analyze_agents(data, findings):
    # type: (Dict[str, Any], List[Finding]) -> None
    # Amendment A4(b): a nonzero status on a service that IS currently
    # running (pid set) is macOS's normal record of a previous sleep/wake
    # kill, not an ongoing failure. Only consider services that are not
    # running, and never emit more than AGENT_FINDING_LIMIT findings.
    not_running = [
        svc for svc in data["agents"].get("failing", [])
        if svc.get("pid") is None
    ]
    if not not_running:
        return

    total = len(not_running)
    to_report = not_running[:AGENT_FINDING_LIMIT]
    for i, svc in enumerate(to_report):
        evidence = "終了コード %d" % svc["status"]
        is_last_shown = i == len(to_report) - 1
        if is_last_shown and total > AGENT_FINDING_LIMIT:
            evidence += " (他に %d 件、計 %d 件が停止中で異常終了しています)" % (
                total - AGENT_FINDING_LIMIT,
                total,
            )
        findings.append(
            Finding(
                severity="info",
                title="%s が異常終了しています" % svc["label"],
                evidence=evidence,
                why=(
                    "常駐サービスが起動しておらず、かつ異常終了コードを"
                    "記録しています。スリープ復帰時のものではなく、"
                    "現在も停止したままである可能性があります"
                ),
                action_cmd="launchctl print gui/$(id -u)/%s" % shlex.quote(svc["label"]),
                action_expect=(
                    "このサービスの詳細な状態と最後の終了理由を表示します。"
                    "不要なら launchctl bootout で停止できます"
                ),
            )
        )


def analyze(data, home=None):
    # type: (Dict[str, Any], Optional[str]) -> List[Finding]
    """収集データから所見を生成し、重大度順に返す。"""
    if home is None:
        home = os.path.expanduser("~")
    findings = []  # type: List[Finding]
    _analyze_budget(data, findings)
    _analyze_cpu(data, findings)
    _analyze_memory(data, findings)
    _analyze_storage(data, findings, home)
    _analyze_reclaimable(data, findings, home)
    _analyze_thermal(data, findings)
    _analyze_agents(data, findings)
    return sort_findings(findings)
