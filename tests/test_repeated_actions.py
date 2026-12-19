import json
import os
import tempfile
import unittest
from importlib import import_module
from pathlib import Path

analyze = import_module("examples.harbor-terminus.repeated_actions").analyze


class RepetitionControls(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def exchange(
        self,
        number,
        command,
        stdout="ok",
        *,
        mode="execute",
        code=0,
        timeout=10,
        interface=None,
        wall_seconds=None,
    ):
        prefix = f"tool-{number:03}"
        request = {
            "mode": mode,
            "arguments": {"command": command},
            "timeout": timeout,
            "interface": interface,
        }
        (self.root / f"{prefix}.request.json").write_text(json.dumps(request))
        result = self.root / f"{prefix}.result.json"
        result.write_text(
            json.dumps(
                {
                    "stdout": stdout,
                    "stderr": "",
                    "returncode": code,
                    "stopped_by": None,
                    "wall_seconds": wall_seconds,
                }
            )
        )
        os.utime(result, (1000 + number, 1000 + number))

    def test_unchanged_poll_and_side_effect_are_only_candidates(self):
        for command in ("cat job.status", "echo tick >> journal", "python -m unittest"):
            with self.subTest(command=command):
                self.exchange(1, command)
                self.exchange(2, command)
                [burst] = analyze(self.root)["bursts"]
                self.assertEqual(burst["calls"], 2)
                self.assertIsNone(burst["repeat_seconds"])
                self.assertNotIn("command", burst)

    def test_changed_observation_action_budget_and_missing_indices_split_bursts(self):
        self.exchange(1, "cat job.status", "pending")
        self.exchange(2, "cat job.status", "ready")
        self.exchange(3, "cat job.status", "ready", code=1)
        self.exchange(4, "cat job.status", "ready", timeout=20, code=1)
        self.exchange(6, "cat job.status", "ready", timeout=20, code=1)
        self.exchange(7, "cat other.status", "ready", timeout=20, code=1)
        self.assertEqual(analyze(self.root)["bursts"], [])

    def test_intervening_edit_missing_result_and_separate_attempt_break_adjacency(self):
        self.exchange(1, "python -m unittest")
        self.exchange(2, "update source", mode="edit_file")
        self.exchange(3, "python -m unittest")
        self.exchange(4, "python -m unittest")
        (self.root / "tool-004.result.json").unlink()
        self.exchange(5, "python -m unittest")
        self.assertEqual(analyze(self.root)["bursts"], [])
        with tempfile.TemporaryDirectory() as tmp:
            self.root = Path(tmp)
            self.exchange(6, "python -m unittest")
            self.assertEqual(analyze(self.root)["bursts"], [])

    def test_same_request_with_varying_results_across_the_attempt(self):
        command = "time private-work"
        self.exchange(1, command, "private-result")
        self.exchange(2, "edit", mode="edit_file")
        self.exchange(3, command, "private-result")
        self.exchange(4, command, "private-result", code=1)
        self.exchange(5, command, "different", timeout=20)
        self.exchange(6, command, "different", interface={"tool": "run_checks"})
        self.exchange(7, command)
        (self.root / "tool-007.result.json").unlink()
        report = analyze(self.root)
        self.assertEqual(report["bursts"], [])
        self.assertEqual(
            report["varying_results"],
            [{"tool": "bash", "indices": [1, 3, 4], "distinct_results": 2}],
        )
        self.assertNotIn("private", str(report))
        (group,) = analyze(self.root, include_commands=True)["varying_results"]
        self.assertEqual(group["command"], command)
        self.exchange(4, command, "private-result")
        self.assertEqual(analyze(self.root)["varying_results"], [])
        self.exchange(4, command, "different", timeout=20)
        self.assertEqual(analyze(self.root)["varying_results"], [])

    def test_public_check_interface_and_recorded_clock(self):
        messages = []
        for number in range(1, 6):
            command = "check input"
            interface = {
                "tool": "run_checks",
                "arguments": {"command": command, "cwd": "."},
            }
            if number == 1:
                interface = None
            self.exchange(number, command, interface=interface)
            name = "run_checks" if interface else "bash"
            function = {"name": name, "arguments": json.dumps({"command": command})}
            messages.append(
                {
                    "role": "assistant",
                    "tool_calls": [{"id": str(number), "function": function}],
                }
            )
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": str(number),
                    "extra": {"timestamp": 1000 + number},
                }
            )
        path = self.root / "trajectory.json"
        path.write_text(json.dumps({"messages": messages}))
        [burst] = analyze(self.root)["bursts"]
        self.assertEqual(
            (burst["tool"], burst["first"], burst["last"]), ("run_checks", 2, 5)
        )
        self.assertEqual(
            (burst["repeat_seconds"], burst["after_third_seconds"]), (3, 1)
        )
        os.utime(self.root / "tool-004.result.json", (2000, 2000))
        self.assertIsNone(analyze(self.root)["bursts"][0]["repeat_seconds"])

    def test_shared_lines_count_bytes_once_and_only_across_commands(self):
        common = "αβγ = 1048576\n" * 5
        self.exchange(1, common)
        self.exchange(2, "ls")
        self.exchange(3, "other\n" + common + "changed", stdout="different")
        self.exchange(4, common, interface={"tool": "run_checks"})
        self.exchange(5, common)
        (self.root / "tool-005.result.json").unlink()
        result = analyze(self.root)["multiline_reuse"]
        self.assertEqual(result["repeated_bytes"], len(common.encode()))
        [hit] = result["matches"]
        self.assertEqual((hit["tool"], hit["earlier_tool"]), (3, 1))
        self.assertIsNone(hit["wall_seconds"])
        self.assertIsNone(result["first_threshold_tool"])
        self.assertNotIn("αβγ", str(result))

    def test_threshold_and_time_use_only_completed_prior_exchanges(self):
        common = "print('repeated')\n" * 90
        for i in range(1, 6):
            self.exchange(i, common + f"print({i})")
            path = self.root / f"tool-{i:03}.result.json"
            result = json.loads(path.read_bytes())
            result["wall_seconds"] = 3.5 if i == 4 else -1
            path.write_text(json.dumps(result))
        reuse = analyze(self.root)["multiline_reuse"]
        self.assertEqual(reuse["first_threshold_tool"], 4)
        self.assertEqual(
            [m["wall_seconds"] for m in reuse["matches"]], [None, None, 3.5, None]
        )
        self.assertEqual(reuse["repeated_bytes"], 4 * len(common.encode()))

    def trajectory(self, commands, name="bash"):
        messages = []
        for number, command in commands:
            messages.append(
                {
                    "role": "assistant",
                    "tool_calls": [
                        {
                            "id": str(number),
                            "function": {
                                "name": name,
                                "arguments": json.dumps({"command": command}),
                            },
                        }
                    ],
                }
            )
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": str(number),
                    "extra": {"timestamp": 1000 + number},
                }
            )
        (self.root / "trajectory.json").write_text(json.dumps({"messages": messages}))

    def test_short_cycle_report(self):
        self.exchange(1, "check a", "a")
        self.exchange(2, "check b", "b")
        self.exchange(3, "check a", "a")
        self.exchange(4, "check b", "b")
        self.trajectory(
            [(1, "check a"), (2, "check b"), (3, "check a"), (4, "check b")]
        )
        [cycle] = analyze(self.root)["cycles"]
        self.assertEqual(cycle["indices"], [1, 2, 3, 4])
        self.assertEqual(cycle["gaps"], [1, 1, 1])
        self.assertEqual(cycle["distinct_observations"], 2)
        self.assertEqual(cycle["cycle_length"], 2)
        self.assertEqual(cycle["repeat_seconds"], 3.0)
        self.assertNotIn("check a", str(cycle))
        [full] = analyze(self.root, include_commands=True)["cycles"]
        self.assertEqual(full["commands"], ["check a", "check b"])

    def test_recurrence_across_intervening_edit(self):
        self.exchange(1, "poll job", "pending")
        self.exchange(2, "edit source", mode="edit_file")
        self.exchange(3, "poll job", "pending")
        self.trajectory([(1, "poll job"), (3, "poll job")])
        report = analyze(self.root)
        self.assertEqual(report["bursts"], [])
        [recur] = report["recurrences"]
        self.assertEqual(recur["indices"], [1, 3])
        self.assertEqual(recur["gaps"], [2])
        self.assertEqual(recur["distinct_observations"], 1)
        self.assertEqual(recur["repeat_seconds"], 2.0)
        self.assertEqual(recur["checkpoint_context"], [])
        self.assertNotIn("command", recur)

    def test_checkpoint_request_and_missing_numbers(self):
        self.exchange(1, "poll job", "pending")
        (self.root / "tool-002.request.json").write_text(
            json.dumps(
                {
                    "mode": "adapter-control",
                    "name": "checkpoint_context",
                    "executed": False,
                }
            )
        )
        self.exchange(4, "poll job", "pending")
        [recur] = analyze(self.root)["recurrences"]
        self.assertEqual(recur["indices"], [1, 4])
        self.assertEqual(recur["gaps"], [3])
        self.assertEqual(recur["checkpoint_context"], [2])
        self.assertEqual(recur["missing_ranges"], [[3, 3]])

    def test_timed_run_checks_recurrence_and_default_digest_only(self):
        interface = {"tool": "run_checks", "arguments": {"command": "pytest"}}
        self.exchange(1, "pytest", "pass", interface=interface)
        self.exchange(2, "edit source", mode="edit_file")
        self.exchange(3, "pytest", "pass", interface=interface)
        self.trajectory([(1, "pytest"), (3, "pytest")], name="run_checks")
        report = analyze(self.root)
        [recur] = report["recurrences"]
        self.assertEqual(recur["tool"], "run_checks")
        self.assertEqual(recur["indices"], [1, 3])
        self.assertEqual(recur["repeat_seconds"], 2.0)
        self.assertNotIn("command", recur)
        self.assertNotIn("pytest", str(report))
        [recur_with] = analyze(self.root, include_commands=True)["recurrences"]
        self.assertEqual(recur_with["command"], "pytest")

    def test_local_cycle_after_edit_and_before_checkpoint(self):
        self.exchange(1, "edit", mode="edit_file")
        for i, c in enumerate("ABAB", 2):
            self.exchange(i, c)
        self.exchange(6, "", mode="checkpoint_context")
        [cycle] = analyze(self.root)["cycles"]
        self.assertEqual(cycle["indices"], [2, 3, 4, 5])
        self.assertEqual(cycle["checkpoint_context"], [6])
        self.assertEqual(cycle["distinct_observations"], 1)
        self.exchange(4, "", mode="checkpoint_context")
        self.assertFalse(analyze(self.root)["cycles"])

    def test_complete_rotations_at_an_offset(self):
        for i, c in enumerate("DABABA", 1):
            self.exchange(i, c)
        [cycle] = analyze(self.root)["cycles"]
        self.assertEqual(cycle["indices"], [2, 3, 4, 5])
        for i, c in enumerate("DABCABCABC", 1):
            self.exchange(i, c)
        [cycle] = analyze(self.root)["cycles"]
        self.assertEqual(cycle["cycle_length"], 3)
        self.assertEqual(cycle["indices"], list(range(2, 11)))
        (self.root / "tool-005.result.json").unlink()
        self.assertFalse(analyze(self.root)["cycles"])

    def test_visits_collapse_bursts_and_count_changed_results_separately(self):
        for i, state in enumerate(
            ["pending", "pending", "ready", "pending", "pending"], 1
        ):
            self.exchange(i, "poll", state)
        report = analyze(self.root)
        [recur] = report["recurrences"]
        self.assertEqual(recur["indices"], [1, 4])
        self.assertEqual(recur["visit_ends"], [2, 5])
        self.assertEqual(recur["gaps"], [2])
        self.assertEqual(recur["distinct_observations"], 2)
        self.assertEqual(len(report["bursts"]), 2)
        self.assertEqual(report["varying_results"][0]["distinct_results"], 2)
        self.assertNotIn("pending", str(report))

    def test_a_hole_alone_is_not_work_and_stays_compact(self):
        self.exchange(1, "inspect")
        self.exchange(10**9, "inspect")
        self.assertFalse(analyze(self.root)["recurrences"])
        self.exchange(2, "edit", mode="edit_file")
        [recur] = analyze(self.root)["recurrences"]
        self.assertEqual(recur["missing_ranges"], [[3, 10**9 - 1]])
        self.assertIsNone(recur["repeat_seconds"])

    def test_cycles_require_consecutive_tool_numbers(self):
        for i, c in zip((1, 2, 4, 5), "ABAB"):
            self.exchange(i, c)
        self.assertFalse(analyze(self.root)["cycles"])
        self.exchange(3, "", mode="checkpoint_context")
        report = analyze(self.root)
        self.assertFalse(report["cycles"])
        self.assertEqual(
            [r["checkpoint_context"] for r in report["recurrences"]], [[3], [3]]
        )

    def test_report_limits_are_disclosed_independently(self):
        for i in range(21):
            for j, c in enumerate("ABAB", 1):
                self.exchange(4 * i + j, f"{c}{i}")
        report = analyze(self.root)
        self.assertEqual(report["exact_repeats"]["revisit"], 42)
        for key in ("cycles", "recurrences"):
            self.assertEqual(len(report[key]), 20)
            self.assertTrue(report[key + "_truncated"])

    def test_ambiguous_clock_cannot_time_a_recurrence(self):
        self.exchange(1, "read")
        self.exchange(2, "edit", mode="edit_file")
        self.exchange(3, "read")
        self.trajectory([(3, "read"), (1, "read"), (1, "read")])
        [recur] = analyze(self.root)["recurrences"]
        self.assertIsNone(recur["repeat_seconds"])

    def test_exact_repeats_partition_and_time(self):
        self.exchange(1, "cmd", wall_seconds=12)
        self.exchange(2, "cmd", wall_seconds=0.1)
        self.exchange(4, "cmd", wall_seconds=0.2)
        self.exchange(5, "cmd", "changed")
        self.exchange(6, "cmd", wall_seconds=0.3)
        self.exchange(7, "edit", mode="edit_file")
        self.exchange(8, "cmd", wall_seconds=True)
        self.exchange(10, "edit", mode="edit_file")
        self.exchange(11, "cmd")
        report = analyze(self.root)["exact_repeats"]
        self.assertEqual(
            report,
            {
                "total": 5,
                "adjacent": 1,
                "gap_only": 1,
                "revisit": 3,
                "timed": 3,
                "known_wall_seconds": 0.6,
            },
        )
        self.assertEqual(
            analyze(self.root, include_commands=True)["exact_repeats"], report
        )

    def test_repeat_clock_counts_zero_and_rounds_only_the_sum(self):
        timings = [9, 0, -1, "1", float("inf"), float("nan"), 0.0004, 0.0004]
        for i, seconds in enumerate(timings, 1):
            self.exchange(i, "poll", wall_seconds=seconds)
        counts = analyze(self.root)["exact_repeats"]
        self.assertEqual(counts["total"], 7)
        self.assertEqual(counts["timed"], 3)
        self.assertEqual(counts["known_wall_seconds"], 0.001)
