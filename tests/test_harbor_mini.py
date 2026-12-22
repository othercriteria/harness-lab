"""Exercise the real upstream loop without Docker, a GPU or a model service."""

import json
import os
import sys
import tempfile
import unittest
from importlib import import_module
from pathlib import Path
from unittest.mock import patch


class MiniTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        example = Path(__file__).resolve().parents[1] / "examples/harbor-terminus"
        with (
            patch.dict(os.environ),
            patch.object(sys, "path", [str(example), *sys.path]),
        ):
            cls.mini = import_module("mini_loop")
            cls.profile = import_module("worker_profile").GLIMMER_DFLASH

    def test_scripted_control_and_no_container_warmup(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "control"
            replies = [
                dict(stdout="ready\n", stderr="", returncode=0),
                dict(stdout="", stderr="", returncode=-9, stopped_by="tool_wall_limit"),
                dict(stdout="x" * 12000, stderr="", returncode=0),
                dict(
                    stdout="COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT\n",
                    stderr="",
                    returncode=0,
                ),
            ]
            origin = "http://127.0.0.1:1"
            with patch.object(self.mini, "docker_tool", side_effect=replies) as execute:
                self.mini.run(
                    "control", output, "A task", origin, "a" * 12, self.profile, 9, 900
                )
                self.assertEqual(execute.call_count, 4)
                for cid, command, seconds in (c.args for c in execute.call_args_list):
                    self.assertEqual(cid, "a" * 12)
                    self.assertTrue(command.startswith("exec 2>&1\n"))
                    self.assertEqual(seconds, 1)
                first = json.loads((output / "request-001.json").read_bytes())
                self.assertEqual(first["seed"], 9)
                self.assertEqual(first["tools"], [self.mini.BASH_TOOL])
                last = json.loads((output / "request-004.json").read_bytes())
                self.assertIn("tool_wall_limit", last["messages"][-3]["content"])
                self.assertEqual(
                    json.loads(last["messages"][-1]["content"])["elided_chars"], 2000
                )
                incomplete = json.loads(
                    (output / "incomplete/outcome.json").read_bytes()
                )
                self.assertEqual(incomplete["exit_status"], "RepeatedFormatError")
                self.assertEqual(incomplete["commands"], 0)
                with patch.object(self.mini.LocalChat, "_query") as query:
                    self.mini.run(
                        "warm",
                        output / "warm",
                        "A task",
                        origin,
                        "",
                        self.profile,
                        9,
                        90,
                    )
                    query.assert_called_once_with(first["messages"])
                self.assertEqual(execute.call_count, 4)

    def test_invalid_destination_never_dispatches(self):
        with patch.object(self.mini, "docker_tool") as execute:
            for cid in ("", "-it", "123", "a" * 12 + "\n"):
                with self.assertRaises(ValueError):
                    self.mini.TaskBash(cid, Path("."), 0)
            for origin, profile in (
                ("http://example.com:80", self.profile),
                ("http://127.0.0.1:1", "unknown"),
            ):
                with self.assertRaises(ValueError):
                    self.mini.LocalChat(origin, Path("."), profile, 0, 0)
            execute.assert_not_called()
