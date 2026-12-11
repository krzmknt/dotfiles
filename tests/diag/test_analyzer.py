import os
import shlex
import unittest

from diag.analyzer import analyze


def empty_data():
    """Data with every item healthy. Individual tests make parts of it abnormal."""
    return {
        "cpu": {"processes": [], "load1": 1.0, "load5": 1.0, "load15": 1.0,
                "error": None},
        "memory": {"page_size_bytes": 16384, "pages": {}, "free_bytes": 8 * 1024 ** 3,
                   "compressed_bytes": 0, "swapins": 0, "swapouts": 0, "error": None},
        "storage": {"volumes": [], "snapshots": [], "dirs": [],
                    "df_error": None, "snapshot_error": None, "du_error": None,
                    "du_truncated": False},
        "thermal": {"cpu_speed_limit": 100, "has_thermal_warning": False,
                    "raw": "", "error": None, "battery_raw": "",
                    "battery_error": None},
        "agents": {"services": [], "failing": [], "error": None},
        "budget_exceeded": False,
        "stalled_phase": None,
    }


class TestAnalyzeCpu(unittest.TestCase):
    def test_runaway_process_is_critical(self):
        data = empty_data()
        data["cpu"]["processes"] = [
            {"pid": 61442, "command": "Google Chrome He", "cpu_percent": 340.2,
             "mem": "859M"}
        ]
        findings = analyze(data)
        self.assertTrue(any(f.severity == "critical" for f in findings))

    def test_runaway_finding_includes_pid_in_action(self):
        data = empty_data()
        data["cpu"]["processes"] = [
            {"pid": 61442, "command": "Google Chrome He", "cpu_percent": 340.2,
             "mem": "859M"}
        ]
        findings = analyze(data)
        cpu_findings = [f for f in findings if "61442" in f.action_cmd]
        self.assertEqual(len(cpu_findings), 1)
        self.assertIn("61442", cpu_findings[0].action_cmd)

    def test_moderate_cpu_is_warning_not_critical(self):
        data = empty_data()
        data["cpu"]["processes"] = [
            {"pid": 100, "command": "foo", "cpu_percent": 95.0, "mem": "10M"}
        ]
        findings = analyze(data)
        sevs = [f.severity for f in findings]
        self.assertIn("warning", sevs)
        self.assertNotIn("critical", sevs)

    def test_idle_process_produces_no_finding(self):
        data = empty_data()
        data["cpu"]["processes"] = [
            {"pid": 1, "command": "launchd", "cpu_percent": 0.4, "mem": "22M"}
        ]
        self.assertEqual(analyze(data), [])

    def test_kernel_task_points_to_thermal_not_kill(self):
        # Amendment A1: kernel_task is PID 0, cannot be sampled/killed.
        # High CPU on it is a symptom of thermal control, not a runaway process.
        data = empty_data()
        data["cpu"]["processes"] = [
            {"pid": 0, "command": "kernel_task", "cpu_percent": 250.0, "mem": "0M"}
        ]
        findings = analyze(data)
        self.assertEqual(len(findings), 1)
        f = findings[0]
        self.assertEqual(f.severity, "warning")
        self.assertIn("kernel_task", f.title)
        self.assertNotIn("sample", f.action_cmd)
        self.assertNotIn("kill", f.action_cmd)
        self.assertEqual(f.action_cmd, "pmset -g therm")
        self.assertNotIn("kill", f.action_expect)

    def test_top_process_produces_no_finding(self):
        # Amendment A2: `top` itself is a measurement artifact, never a finding.
        data = empty_data()
        data["cpu"]["processes"] = [
            {"pid": 13784, "command": "top", "cpu_percent": 6.3, "mem": "5M"}
        ]
        self.assertEqual(analyze(data), [])

    def test_top_process_high_cpu_still_produces_no_finding(self):
        data = empty_data()
        data["cpu"]["processes"] = [
            {"pid": 13784, "command": "top", "cpu_percent": 200.0, "mem": "5M"}
        ]
        self.assertEqual(analyze(data), [])


class TestAnalyzeStorage(unittest.TestCase):
    def test_full_disk_is_critical(self):
        data = empty_data()
        data["storage"]["volumes"] = [
            {"filesystem": "/dev/disk3s2", "total_bytes": 1000, "used_bytes": 950,
             "available_bytes": 50, "capacity_percent": 95,
             "mounted_on": "/System/Volumes/Data"}
        ]
        findings = analyze(data)
        self.assertTrue(any(f.severity == "critical" for f in findings))

    def test_healthy_disk_produces_no_finding(self):
        data = empty_data()
        data["storage"]["volumes"] = [
            {"filesystem": "/dev/disk3s2", "total_bytes": 1000, "used_bytes": 300,
             "available_bytes": 700, "capacity_percent": 30,
             "mounted_on": "/"}
        ]
        self.assertEqual(analyze(data), [])

    def test_snapshot_finding_includes_delete_command(self):
        data = empty_data()
        data["storage"]["snapshots"] = ["com.apple.TimeMachine.2026-09-08-120000.local"]
        findings = analyze(data)
        snap = [f for f in findings if "tmutil" in f.action_cmd]
        self.assertEqual(len(snap), 1)
        self.assertIn("2026-09-08-120000", snap[0].action_cmd)

    def test_devfs_volume_produces_no_finding(self):
        # Amendment A3: pseudo/ephemeral filesystems are full by design.
        data = empty_data()
        data["storage"]["volumes"] = [
            {"filesystem": "devfs", "total_bytes": 1000, "used_bytes": 1000,
             "available_bytes": 0, "capacity_percent": 100, "mounted_on": "/dev"}
        ]
        self.assertEqual(analyze(data), [])

    def test_private_var_folders_volume_produces_no_finding(self):
        data = empty_data()
        data["storage"]["volumes"] = [
            {"filesystem": "map -hosts", "total_bytes": 1000, "used_bytes": 980,
             "available_bytes": 20, "capacity_percent": 98,
             "mounted_on": "/private/var/folders/zz/tmp123/T"}
        ]
        self.assertEqual(analyze(data), [])

    def test_system_volumes_data_at_92_percent_is_critical(self):
        data = empty_data()
        data["storage"]["volumes"] = [
            {"filesystem": "/dev/disk3s5", "total_bytes": 1000, "used_bytes": 920,
             "available_bytes": 80, "capacity_percent": 92,
             "mounted_on": "/System/Volumes/Data"}
        ]
        findings = analyze(data)
        self.assertTrue(any(f.severity == "critical" for f in findings))

    def test_coresimulator_volume_under_volumes_still_reported(self):
        # /Volumes/* is in the allowed prefix list per the amendment.
        data = empty_data()
        data["storage"]["volumes"] = [
            {"filesystem": "/dev/disk9s1", "total_bytes": 1000, "used_bytes": 850,
             "available_bytes": 150, "capacity_percent": 85,
             "mounted_on": "/Volumes/CoreSimulator"}
        ]
        findings = analyze(data)
        self.assertTrue(any(f.severity == "warning" for f in findings))

    def test_home_directory_itself_produces_no_dir_finding(self):
        # Amendment A4(a): du always emits the parent total as the largest entry.
        data = empty_data()
        home = "/Users/testuser"
        data["storage"]["dirs"] = [
            {"path": home, "bytes": 200 * 1024 ** 3},
        ]
        findings = analyze(data, home=home)
        self.assertEqual(findings, [])

    def test_other_large_dir_still_reported_when_home_excluded(self):
        data = empty_data()
        home = "/Users/testuser"
        data["storage"]["dirs"] = [
            {"path": home, "bytes": 200 * 1024 ** 3},
            {"path": home + "/Library", "bytes": 50 * 1024 ** 3},
        ]
        findings = analyze(data, home=home)
        self.assertEqual(len(findings), 1)
        self.assertIn(home + "/Library", findings[0].title)

    def test_nested_dir_under_reported_parent_is_skipped(self):
        data = empty_data()
        data["storage"]["dirs"] = [
            {"path": "/Users/test/Parallels", "bytes": 53 * 1024 ** 3},
            {"path": "/Users/test/Parallels/Windows 11.pvm", "bytes": 53 * 1024 ** 3},
        ]
        findings = analyze(data, home="/Users/test")
        titles = [f.title for f in findings]
        self.assertEqual(len(titles), 1)
        self.assertIn("/Users/test/Parallels", titles[0])
        self.assertNotIn("Windows 11.pvm", titles[0])

    def test_sibling_dirs_are_both_reported(self):
        data = empty_data()
        data["storage"]["dirs"] = [
            {"path": "/Users/test/Library", "bytes": 89 * 1024 ** 3},
            {"path": "/Users/test/Parallels", "bytes": 53 * 1024 ** 3},
        ]
        findings = analyze(data, home="/Users/test")
        self.assertEqual(len(findings), 2)

    def test_prefix_lookalike_is_not_treated_as_child(self):
        data = empty_data()
        data["storage"]["dirs"] = [
            {"path": "/Users/test/Lib", "bytes": 40 * 1024 ** 3},
            {"path": "/Users/test/Library", "bytes": 30 * 1024 ** 3},
        ]
        findings = analyze(data, home="/Users/test")
        self.assertEqual(len(findings), 2)

    def test_dir_with_space_is_shell_quoted(self):
        data = empty_data()
        data["storage"]["dirs"] = [
            {"path": "/Users/test/My Docs", "bytes": 20 * 1024 ** 3},
        ]
        findings = analyze(data, home="/Users/test")
        self.assertEqual(len(findings), 1)
        quoted = shlex.quote("/Users/test/My Docs")
        self.assertIn(quoted + "/*", findings[0].action_cmd)

    def test_dir_with_shell_metacharacters_is_fully_quoted(self):
        data = empty_data()
        malicious = "/Users/test/My Stuff; rm -rf ~"
        data["storage"]["dirs"] = [
            {"path": malicious, "bytes": 20 * 1024 ** 3},
        ]
        findings = analyze(data, home="/Users/test")
        self.assertEqual(len(findings), 1)
        cmd = findings[0].action_cmd
        # The whole dangerous path must be enclosed in single quotes so the
        # shell treats it as one literal argument, not a command separator.
        self.assertIn(shlex.quote(malicious) + "/*", cmd)
        self.assertNotIn("Stuff; rm -rf ~/*", cmd)

    def test_root_volume_uses_depth_limited_du_not_glob(self):
        data = empty_data()
        data["storage"]["volumes"] = [
            {"filesystem": "/dev/disk1", "total_bytes": 1000, "used_bytes": 950,
             "available_bytes": 50, "capacity_percent": 95, "mounted_on": "/"}
        ]
        findings = analyze(data)
        vol_findings = [f for f in findings if "du -sh" in f.action_cmd]
        self.assertEqual(len(vol_findings), 1)
        self.assertIn("du -sh -d 1 / 2>/dev/null", vol_findings[0].action_cmd)
        self.assertNotIn("/*", vol_findings[0].action_cmd)

    def test_volume_mount_with_space_is_shell_quoted(self):
        data = empty_data()
        data["storage"]["volumes"] = [
            {"filesystem": "/dev/disk4s1", "total_bytes": 1000, "used_bytes": 950,
             "available_bytes": 50, "capacity_percent": 95,
             "mounted_on": "/Volumes/My Backup Drive"}
        ]
        findings = analyze(data)
        vol_findings = [f for f in findings if "du -sh" in f.action_cmd]
        self.assertEqual(len(vol_findings), 1)
        quoted = shlex.quote("/Volumes/My Backup Drive")
        self.assertIn(quoted + "/*", vol_findings[0].action_cmd)


class TestAnalyzeReclaimable(unittest.TestCase):
    def test_catalog_entry_over_1gb_produces_finding_naming_cause_and_remedy(self):
        data = empty_data()
        home = "/Users/test"
        ios_ds = home + "/Library/Developer/Xcode/iOS DeviceSupport"
        data["storage"]["dirs"] = [
            {"path": ios_ds, "bytes": int(6.1 * 1024 ** 3)},
        ]
        findings = analyze(data, home=home)
        matches = [f for f in findings if ios_ds in f.title]
        self.assertEqual(len(matches), 1)
        f = matches[0]
        # cause: what created it
        self.assertIn("physical device", f.why)
        # remedy: a concrete removal command
        self.assertIn("rm -rf", f.action_cmd)
        self.assertIn(shlex.quote(ios_ds), f.action_cmd)
        # states how much space is freed
        self.assertIn("6.1", f.action_expect)

    def test_tiny_entry_produces_no_reclaimable_finding(self):
        # DerivedData is normally ~12K on a real machine -- must never fire.
        data = empty_data()
        home = "/Users/test"
        derived = home + "/Library/Developer/Xcode/DerivedData"
        data["storage"]["dirs"] = [
            {"path": derived, "bytes": 12 * 1024},
        ]
        findings = analyze(data, home=home)
        self.assertFalse(any(derived in f.title for f in findings))

    def test_absent_entry_produces_no_finding(self):
        data = empty_data()
        home = "/Users/test"
        data["storage"]["dirs"] = []
        findings = analyze(data, home=home)
        self.assertEqual(findings, [])

    def test_entry_over_5gb_is_warning(self):
        data = empty_data()
        home = "/Users/test"
        ios_ds = home + "/Library/Developer/Xcode/iOS DeviceSupport"
        data["storage"]["dirs"] = [
            {"path": ios_ds, "bytes": int(6.1 * 1024 ** 3)},
        ]
        findings = analyze(data, home=home)
        matches = [f for f in findings if ios_ds in f.title]
        self.assertEqual(matches[0].severity, "warning")

    def test_entry_under_5gb_is_info(self):
        data = empty_data()
        home = "/Users/test"
        caches = home + "/Library/Caches"
        data["storage"]["dirs"] = [
            {"path": caches, "bytes": int(2 * 1024 ** 3)},
        ]
        findings = analyze(data, home=home)
        matches = [f for f in findings if caches in f.title]
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].severity, "info")

    def test_path_with_space_is_shell_quoted(self):
        data = empty_data()
        home = "/Users/test"
        watch_ds = home + "/Library/Developer/Xcode/watchOS DeviceSupport"
        data["storage"]["dirs"] = [
            {"path": watch_ds, "bytes": int(5.3 * 1024 ** 3)},
        ]
        findings = analyze(data, home=home)
        matches = [f for f in findings if watch_ds in f.title]
        self.assertEqual(len(matches), 1)
        self.assertIn(shlex.quote(watch_ds), matches[0].action_cmd)

    def test_npm_cache_uses_tool_command_not_rm(self):
        data = empty_data()
        home = "/Users/test"
        npm_dir = home + "/.npm"
        data["storage"]["dirs"] = [
            {"path": npm_dir, "bytes": int(1.7 * 1024 ** 3)},
        ]
        findings = analyze(data, home=home)
        matches = [f for f in findings if npm_dir in f.title]
        self.assertEqual(len(matches), 1)
        self.assertIn("npm cache clean --force", matches[0].action_cmd)

    def test_coresimulator_uses_simctl_command(self):
        data = empty_data()
        home = "/Users/test"
        devices = home + "/Library/Developer/CoreSimulator/Devices"
        data["storage"]["dirs"] = [
            {"path": devices, "bytes": int(13.4 * 1024 ** 3)},
        ]
        findings = analyze(data, home=home)
        matches = [f for f in findings if devices in f.title]
        self.assertEqual(len(matches), 1)
        self.assertIn("xcrun simctl delete unavailable", matches[0].action_cmd)

    def test_coresimulator_does_not_overpromise_full_size_freed(self):
        # `simctl delete unavailable` only removes devices whose runtime is
        # no longer installed. On a machine where every runtime is still
        # installed this frees 0 bytes, even though the directory itself
        # (13.4 GB here) is huge. The finding must not claim the full
        # measured size will be freed, and must explain the actual
        # (conditional) effect.
        data = empty_data()
        home = "/Users/test"
        devices = home + "/Library/Developer/CoreSimulator/Devices"
        data["storage"]["dirs"] = [
            {"path": devices, "bytes": int(13.4 * 1024 ** 3)},
        ]
        findings = analyze(data, home=home)
        matches = [f for f in findings if devices in f.title]
        self.assertEqual(len(matches), 1)
        expect = matches[0].action_expect
        self.assertNotIn("Frees 13.4 GB", expect)
        self.assertIn("runtime", expect)


    def test_depth_3_catalog_entry_produces_finding_when_present_in_dirs(self):
        # Proves the analyzer half of the depth-3 drill-down: if the
        # collector's dirs list contains a depth-3 catalog path (as it will
        # once storage.py drills to -d 3), the analyzer must still flag it.
        data = empty_data()
        home = "/Users/test"
        ios_ds = home + "/Library/Developer/Xcode/iOS DeviceSupport"
        data["storage"]["dirs"] = [
            {"path": home, "bytes": int(90 * 1024 ** 3)},
            {"path": home + "/Library", "bytes": int(89 * 1024 ** 3)},
            {"path": home + "/Library/Developer", "bytes": int(25 * 1024 ** 3)},
            {"path": home + "/Library/Developer/Xcode", "bytes": int(12 * 1024 ** 3)},
            {"path": ios_ds, "bytes": int(6.1 * 1024 ** 3)},
        ]
        findings = analyze(data, home=home)
        matches = [f for f in findings if ios_ds in f.title]
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].severity, "warning")
        self.assertIn("rm -rf", matches[0].action_cmd)

    def test_evidence_carries_cause_not_a_restated_size(self):
        # The title already states the size ("... is using 6.1 GB").
        # Repeating "6.1 GB (/path)" as evidence tells the user nothing new;
        # evidence must instead carry what created the directory.
        data = empty_data()
        home = "/Users/test"
        ios_ds = home + "/Library/Developer/Xcode/iOS DeviceSupport"
        data["storage"]["dirs"] = [
            {"path": ios_ds, "bytes": int(6.1 * 1024 ** 3)},
        ]
        findings = analyze(data, home=home)
        matches = [f for f in findings if ios_ds in f.title]
        self.assertEqual(len(matches), 1)
        evidence = matches[0].evidence
        self.assertIn("physical device", evidence)
        self.assertIn("Xcode", evidence)
        self.assertNotEqual(evidence, "6.1 GB (%s)" % ios_ds)


class TestVolumeFindingBreakdown(unittest.TestCase):
    def test_evidence_includes_top_contributing_dirs_not_just_percent(self):
        data = empty_data()
        home = "/Users/test"
        data["storage"]["volumes"] = [
            {"filesystem": "/dev/disk3s5", "total_bytes": 100 * 1024 ** 3,
             "used_bytes": 92 * 1024 ** 3, "available_bytes": 8 * 1024 ** 3,
             "capacity_percent": 92, "mounted_on": "/System/Volumes/Data"}
        ]
        data["storage"]["dirs"] = [
            {"path": home, "bytes": 90 * 1024 ** 3},
            {"path": home + "/Library", "bytes": 89 * 1024 ** 3},
            {"path": home + "/Library/Application Support", "bytes": 37 * 1024 ** 3},
            {"path": home + "/Developer", "bytes": 25 * 1024 ** 3},
        ]
        findings = analyze(data, home=home)
        vol_findings = [f for f in findings if "System/Volumes/Data" in f.title]
        self.assertEqual(len(vol_findings), 1)
        evidence = vol_findings[0].evidence
        # the finding names the actual contributing directories and their
        # sizes, not just the raw percentage restated with nothing else
        self.assertIn("Library", evidence)
        self.assertIn("89.0", evidence)
        self.assertIn("Developer", evidence)
        self.assertIn("25.0", evidence)
        self.assertNotIn(home, evidence.splitlines()[0])

    def test_breakdown_suppresses_descendant_when_ancestor_present(self):
        # depth-3 drill-down means dirs can contain both a parent and its
        # descendant with (near-)identical byte counts, e.g. Parallels and
        # Parallels/Windows 11.pvm. Counting both wastes a breakdown slot on
        # the same bytes twice.
        data = empty_data()
        home = "/Users/test"
        data["storage"]["volumes"] = [
            {"filesystem": "/dev/disk3s5", "total_bytes": 500 * 1024 ** 3,
             "used_bytes": 460 * 1024 ** 3, "available_bytes": 40 * 1024 ** 3,
             "capacity_percent": 92, "mounted_on": "/System/Volumes/Data"}
        ]
        data["storage"]["dirs"] = [
            {"path": home, "bytes": 300 * 1024 ** 3},
            {"path": home + "/Library", "bytes": int(90.4 * 1024 ** 3)},
            {"path": home + "/Parallels", "bytes": int(53.7 * 1024 ** 3)},
            {"path": home + "/Parallels/Windows 11.pvm", "bytes": int(53.7 * 1024 ** 3)},
            {"path": home + "/Parallels/Windows 11.pvm/Win10.hdd", "bytes": int(49.5 * 1024 ** 3)},
            {"path": home + "/ghq", "bytes": int(30.1 * 1024 ** 3)},
        ]
        findings = analyze(data, home=home)
        vol_findings = [f for f in findings if "System/Volumes/Data" in f.title]
        self.assertEqual(len(vol_findings), 1)
        evidence = vol_findings[0].evidence
        self.assertIn("Parallels", evidence)
        self.assertNotIn("Windows 11.pvm", evidence)
        self.assertNotIn("Win10.hdd", evidence)
        # the slot freed up by suppressing the descendants is used by ghq
        self.assertIn("ghq", evidence)


class TestAnalyzeThermal(unittest.TestCase):
    def test_throttling_is_critical(self):
        data = empty_data()
        data["thermal"]["cpu_speed_limit"] = 62
        data["thermal"]["has_thermal_warning"] = True
        findings = analyze(data)
        self.assertTrue(any(f.severity == "critical" for f in findings))

    def test_full_speed_produces_no_finding(self):
        self.assertEqual(analyze(empty_data()), [])


class TestAnalyzeAgents(unittest.TestCase):
    def test_failing_agent_produces_finding(self):
        data = empty_data()
        data["agents"]["failing"] = [
            {"pid": None, "status": 78, "label": "com.example.brokenagent"}
        ]
        findings = analyze(data)
        self.assertTrue(any("com.example.brokenagent" in f.title for f in findings))

    def test_running_service_with_pid_produces_no_finding(self):
        # Amendment A4(b): status -9 on a RUNNING service is a normal record
        # of a previous sleep/wake kill, not an ongoing failure.
        data = empty_data()
        data["agents"]["failing"] = [
            {"pid": 4242, "status": -9, "label": "com.apple.somerunningservice"}
        ]
        self.assertEqual(analyze(data), [])

    def test_many_failing_agents_capped_at_five_findings(self):
        # Amendment A4(b): must never carry more than 5 agent findings.
        data = empty_data()
        data["agents"]["failing"] = [
            {"pid": None, "status": -9, "label": "com.example.agent%d" % i}
            for i in range(141)
        ]
        findings = analyze(data)
        agent_findings = [f for f in findings if "launchctl" in f.action_cmd
                          or "com.example.agent" in f.title
                          or "background service" in f.title]
        self.assertLessEqual(len(agent_findings), 5)

    def test_agent_label_with_metacharacter_is_quoted_but_id_u_is_not(self):
        data = empty_data()
        data["agents"]["failing"] = [
            {"pid": None, "status": 78, "label": "com.example.a b; rm -rf ~"}
        ]
        findings = analyze(data)
        agent_findings = [f for f in findings if "launchctl" in f.action_cmd]
        self.assertEqual(len(agent_findings), 1)
        cmd = agent_findings[0].action_cmd
        self.assertIn(shlex.quote("com.example.a b; rm -rf ~"), cmd)
        # $(id -u) must remain unquoted so the shell evaluates it.
        self.assertIn("$(id -u)", cmd)
        self.assertNotIn("'$(id -u)'", cmd)


class TestAnalyzeBudget(unittest.TestCase):
    def test_budget_exceeded_is_first_and_critical(self):
        data = empty_data()
        data["budget_exceeded"] = True
        data["stalled_phase"] = "storage"
        findings = analyze(data)
        self.assertGreater(len(findings), 0)
        self.assertEqual(findings[0].severity, "critical")
        self.assertIn("600", findings[0].title)

    def test_stalled_phase_named_in_evidence(self):
        data = empty_data()
        data["budget_exceeded"] = True
        data["stalled_phase"] = "storage"
        findings = analyze(data)
        self.assertIn("storage", findings[0].evidence)


class TestAnalyzeOrdering(unittest.TestCase):
    def test_critical_sorts_before_warning(self):
        data = empty_data()
        data["cpu"]["processes"] = [
            {"pid": 1, "command": "warn", "cpu_percent": 95.0, "mem": "1M"},
            {"pid": 2, "command": "crit", "cpu_percent": 300.0, "mem": "1M"},
        ]
        findings = analyze(data)
        self.assertEqual(findings[0].severity, "critical")

    def test_all_healthy_returns_empty_list(self):
        self.assertEqual(analyze(empty_data()), [])


if __name__ == "__main__":
    unittest.main()
