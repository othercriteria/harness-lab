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
                {"stdout": stdout, "stderr": "", "returncode": code, "stopped_by": None}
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
