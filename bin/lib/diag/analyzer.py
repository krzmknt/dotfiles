"""Applies thresholds to the collected data and produces Findings.

This is the only place that knows the thresholds; collectors make no
judgements. This module only builds strings and never executes anything
(no subprocess, no kill, no rm).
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
            "Xcode saves debug symbols for the iOS version of every physical "
            "device you connect. Symbols for old versions are regenerated if "
            "you reconnect such a device, so they are safe to delete"
        ),
        "cmd": "rm -rf %s",
        "regenerates": True,
    },
    {
        "rel_path": "Library/Developer/Xcode/watchOS DeviceSupport",
        "cause": (
            "Xcode saves debug symbols for the watchOS version of every "
            "physical device you connect. Symbols for old versions are "
            "regenerated if you reconnect such a device, so they are safe to "
            "delete"
        ),
        "cmd": "rm -rf %s",
        "regenerates": True,
    },
    {
        "rel_path": "Library/Developer/Xcode/DerivedData",
        "cause": "Intermediate build products from Xcode",
        "cmd": "rm -rf %s",
        "regenerates": True,
        "regen_note": "The next build will be slower, but everything is regenerated",
    },
    {
        "rel_path": "Library/Developer/Xcode/Archives",
        "cause": "Old build archives kept in the Xcode Organizer",
        "cmd": "rm -rf %s",
        "regenerates": False,
        "regen_note": "Archives you have already distributed are safe to delete, but they cannot be regenerated",
    },
    {
        "rel_path": "Library/Developer/CoreSimulator/Devices",
        "cause": (
            "Data for each iOS/watchOS simulator device (per runtime). It "
            "grows as unused runtimes and devices pile up. Remove whole "
            "runtimes in Xcode > Settings > Platforms, or individual devices "
            "with xcrun simctl delete <device-id>"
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
            "Frees only the devices whose runtime has already been "
            "uninstalled; if every runtime is still installed, it frees 0 "
            "bytes. How much is freed cannot be known before running it. To "
            "remove a specific runtime or device, use Xcode > Settings > "
            "Platforms or xcrun simctl delete <device-id>"
        ),
    },
    {
        "rel_path": "Library/Caches",
        "cause": "Caches written by individual apps",
        "cmd": "rm -rf %s/*",
        "regenerates": True,
        "regen_note": "Apps regenerate their caches as needed",
    },
    {
        "rel_path": ".npm",
        "cause": "npm's download cache of fetched packages",
        "cmd": "npm cache clean --force",
        "regenerates": True,
        "regen_note": "Packages are simply downloaded again on the next install",
    },
    {
        "rel_path": "Library/Logs",
        "cause": "Log files written by individual apps",
        "cmd": "rm -rf %s/*",
        "regenerates": True,
        "regen_note": "Deleting them does not affect anything; apps write new logs as needed",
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
    """Return whether path is a descendant of ancestor, on path-component boundaries.

    "/Users/a/Lib" is not an ancestor of "/Users/a/Library" (a bare
    startswith would get this wrong).
    """
    return path.startswith(ancestor + os.path.sep)


def _is_descendant_of_any(path, ancestors):
    # type: (str, List[str]) -> bool
    return any(_is_descendant_of(path, ancestor) for ancestor in ancestors)


def _analyze_budget(data, findings):
    # type: (Dict[str, Any], List[Finding]) -> None
    if not data.get("budget_exceeded"):
        return
    phase = data.get("stalled_phase") or "unknown"
    findings.append(
        Finding(
            severity="critical",
            title="The diagnosis itself took over 600 seconds, which is a sign of a system problem",
            evidence="Stalled phase: %s" % phase,
            why=(
                "This diagnosis normally finishes within 600 seconds. Running "
                "over suggests commands are hanging because of disk I/O "
                "trouble or a misbehaving launchd. The remaining results are "
                "partial"
            ),
            action_cmd="sudo fs_usage -w -f filesys | head -50",
            action_expect=(
                "Shows file system activity in real time. A process hogging "
                "I/O will show up there repeatedly"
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
                    title="kernel_task is using %.1f%% CPU" % cpu,
                    evidence="PID %s / %.1f%%" % (proc.get("pid"), cpu),
                    why=(
                        "kernel_task is not a regular process: macOS uses it to "
                        "deliberately soak up CPU cycles when the CPU runs hot. "
                        "This is a symptom of heat, not a runaway process. It "
                        "cannot be sampled or killed (PID 0)"
                    ),
                    action_cmd="pmset -g therm",
                    action_expect=(
                        "Shows the current thermal state. The fix is cooling "
                        "the Mac down (clean the vents, improve airflow), not "
                        "terminating a process"
                    ),
                )
            )
            continue

        severity = "critical" if cpu >= CPU_CRITICAL else "warning"
        findings.append(
            Finding(
                severity=severity,
                title="%s is using %.1f%% CPU" % (command, cpu),
                evidence="PID %d / %.1f%% / memory %s"
                % (proc["pid"], cpu, proc.get("mem", "unknown")),
                why=(
                    "It takes CPU time away from other processes and slows "
                    "down the whole system. It also causes fan noise and heat"
                ),
                action_cmd="sample %d 10 -file /tmp/diag-sample-%d.txt"
                % (proc["pid"], proc["pid"]),
                action_expect=(
                    "Samples its stacks for 10 seconds and saves them to "
                    "/tmp. This shows what it is spending CPU on (waiting on "
                    "the network / disk I/O / an infinite loop) without "
                    "killing it. To kill it: kill %d" % proc["pid"]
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
                title="%d swap-outs have occurred" % mem["swapouts"],
                evidence="swapouts=%d / swapins=%d"
                % (mem["swapouts"], mem.get("swapins", 0)),
                why=(
                    "Physical memory is running short and pages are being "
                    "moved to disk. Disk is orders of magnitude slower than "
                    "memory, so everything feels much slower"
                ),
                action_cmd="ps aux -m | head -10",
                action_expect=(
                    "Lists processes by memory usage, largest first. Quitting "
                    "the ones you do not need reduces swapping"
                ),
            )
        )


def _du_command_for_mount(mounted_on):
    # type: (str) -> str
    """Build the suggested du command for a mount point.

    The root volume (/) is special-cased. `mounted_on.rstrip("/")` turns "/"
    into "", which would produce `du -sh /*` (a scan of every file system).
    That walks /System and every mounted simulator image, takes minutes and
    floods stderr with permission errors. For root, limit the depth to 1 and
    discard permission errors.
    """
    if mounted_on == "/":
        return "du -sh -d 1 / 2>/dev/null | sort -rh | head -20"
    quoted = shlex.quote(mounted_on.rstrip("/"))
    return "du -sh %s/* | sort -rh | head -20" % quoted


def _top_contributing_dirs(dirs, home):
    # type: (List[Dict[str, Any]], str) -> List[Dict[str, Any]]
    """Return the largest directories under home, excluding home itself.

    The home directory itself is excluded for the same reason as Amendment
    A4(a): it is the parent total du always prints and says nothing useful.

    Because of the depth-3 drill-down, dirs includes deep descendants. Simply
    picking the largest would let a parent (Parallels) and its descendant
    (Parallels/Windows 11.pvm) count the same bytes twice and take two slots.
    Apply the same ancestor suppression as the dir findings
    (_is_descendant_of_any) and drop descendants of directories already
    picked.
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
    """Build the evidence for a volume usage finding, with a breakdown.

    User feedback: "it is at 92%" alone does not say what is using the space.
    So embed the largest contributors from the collected dirs, so the finding
    on its own hints at the cause.
    """
    lines = [
        "%.1f GB free of %.1f GB"
        % (vol["available_bytes"] / GB, vol["total_bytes"] / GB)
    ]
    top_dirs = _top_contributing_dirs(dirs, home)
    if top_dirs:
        breakdown = " / ".join(
            "%s %.1f GB" % (os.path.basename(d["path"].rstrip("/")), d["bytes"] / GB)
            for d in top_dirs
        )
        lines.append("Largest: %s" % breakdown)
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
                title="%s is %d%% full" % (vol["mounted_on"], pct),
                evidence=_format_volume_evidence(vol, dirs, home),
                why=(
                    "With little free space, macOS cannot allocate swap or "
                    "app temp files, which makes the system unstable or "
                    "extremely slow"
                ),
                action_cmd=_du_command_for_mount(vol["mounted_on"]),
                action_expect=(
                    "Lists the top-level directories by size, so you can see "
                    "what is using the space"
                ),
            )
        )

    for snap in storage.get("snapshots", []):
        stamp = snap.replace("com.apple.TimeMachine.", "").replace(".local", "")
        findings.append(
            Finding(
                severity="warning",
                title="A local Time Machine snapshot exists",
                evidence=snap,
                why=(
                    "Local snapshots take up disk space. When space is tight, "
                    "deleting them can free a lot of it"
                ),
                action_cmd="sudo tmutil deletelocalsnapshots %s" % stamp,
                action_expect=(
                    "Deletes this one snapshot and frees the space it used. "
                    "Time Machine backups on external disks are not affected"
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
                title="%s is using %.1f GB" % (d["path"], d["bytes"] / GB),
                evidence="%.1f GB" % (d["bytes"] / GB),
                why="Large directories are the main cause of running out of disk space",
                action_cmd="du -sh %s/* | sort -rh | head -20" % shlex.quote(d["path"]),
                action_expect=(
                    "Lists what is inside this directory by size, to help "
                    "decide what is safe to delete"
                ),
            )
        )
        emitted_paths.append(path_rstripped)
        reported += 1


def _build_reclaimable_cmd(entry, abs_path):
    # type: (Dict[str, Any], str) -> str
    """Build the removal command for a catalog entry.

    Templates that take a path ("rm -rf %s" etc.) get the shlex.quote'd
    absolute path. A tool's own command (npm cache clean --force etc.) takes
    no argument and is returned as is.
    """
    if "%s" in entry["cmd"]:
        return entry["cmd"] % shlex.quote(abs_path)
    return entry["cmd"]


def _analyze_reclaimable(data, findings, home):
    # type: (Dict[str, Any], List[Finding], str) -> None
    """Match against the catalog of known space hogs and report removal candidates.

    Amendment (reclaimable catalog): addresses feedback that "/System/Volumes/
    Data is 92% full" alone does not tell the user what caused it or how to
    reduce it. Show both what created it (cause) and how to remove it
    (remedy).

    Entries that are in the catalog but nearly empty in practice (e.g.
    DerivedData at a few tens of KB) would only add noise, so only entries
    whose measured size is at least RECLAIMABLE_MIN_BYTES are reported.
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
                expect = "Frees %.1f GB. %s" % (size_gb, regen_note)
            elif entry.get("regenerates"):
                expect = "Frees %.1f GB. The contents are regenerated as needed" % size_gb
            else:
                expect = "Frees %.1f GB" % size_gb

        findings.append(
            Finding(
                severity=severity,
                title="%s is using %.1f GB" % (abs_path, size_gb),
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
            title="CPU is limited to %d%% (thermal throttling)" % limit,
            evidence="CPU_Speed_Limit = %d" % limit,
            why=(
                "The CPU is being deliberately slowed down because of heat. "
                "Everything is slow in this state, and it masks the effect of "
                "any other fix"
            ),
            action_cmd="pmset -g therm",
            action_expect=(
                "Shows the current thermal state. Cleaning the vents, quitting "
                "heavy processes or moving to a cooler place will help it "
                "recover"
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
        evidence = "Exit status %d" % svc["status"]
        is_last_shown = i == len(to_report) - 1
        if is_last_shown and total > AGENT_FINDING_LIMIT:
            evidence += " (%d more not shown; %d stopped services exited abnormally in total)" % (
                total - AGENT_FINDING_LIMIT,
                total,
            )
        findings.append(
            Finding(
                severity="info",
                title="%s exited abnormally" % svc["label"],
                evidence=evidence,
                why=(
                    "This background service is not running and recorded an "
                    "abnormal exit status. This is not the usual sleep/wake "
                    "record; it may still be down"
                ),
                action_cmd="launchctl print gui/$(id -u)/%s" % shlex.quote(svc["label"]),
                action_expect=(
                    "Shows the service's detailed state and why it last "
                    "exited. If you do not need it, stop it with launchctl "
                    "bootout"
                ),
            )
        )


def analyze(data, home=None):
    # type: (Dict[str, Any], Optional[str]) -> List[Finding]
    """Produce findings from the collected data, sorted by severity."""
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
