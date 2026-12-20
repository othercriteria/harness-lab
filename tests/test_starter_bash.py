"""Trusted protocol fixtures for the optional WordNet shell, without Docker."""

import json
import sys
import tempfile
import time
import unittest
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace

from harness_lab.context.history import visible_message
from harness_lab.context.recovery import FreshContext
from harness_lab.runtime.control import UnsafeCleanup

starter = import_module("examples.harbor-terminus.starter_bash")
profile = import_module("examples.harbor-terminus.worker_profile")

# A stand-in for the trusted supervisor. Never evaluate the payload.
FIXTURE = """
import json,sys
req=json.loads(sys.stdin.readline())
print(json.dumps({"preview":{"stdout":"working"}}),flush=True)
if req["args"]["command"]=="wait":
    sys.stdin.read()
print(json.dumps(dict(stdout="result",stderr="",returncode=7,wall_seconds=0.02,
    stopped_by="cancelled" if req["args"]["command"]=="wait" else None,
    quiescence={"verified":req["args"]["command"]!="bad"})))
"""


class StarterTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.output = Path(tmp.name)
        self.env = SimpleNamespace(
            output=self.output,
            max_command_bytes=10,
            docker_command=lambda: [sys.executable, "-ISc", FIXTURE],
        )
        self.job = starter.Starter(self.env)

    def action(self, name, **args):
        return self.job.action(
            {"id": "a", "function": {"name": name, "arguments": json.dumps(args)}}
        )

    def call(self, n, name, asynchronous=True, available=15, **args):
        return self.job.operate(
            self.action(name, **args),
            asynchronous,
            self.output / f"tool-{n:03}",
            available,
        )

    def reset_after(self, *actions, asynchronous=True):
        self.addCleanup(self.job.close)
        env = self.env
        env.calls = 0
        env.agent_deadline = time.monotonic() + 300
        env.tool_call_limit = 20
        model = SimpleNamespace(
            calls=len(actions),
            completion_tokens=10,
            limits={"step_limit": 20, "total_completion_token_limit": 1000},
        )
        policy = {
            "after_elapsed_agent_fraction": 0.5,
            "min_remaining_agent_seconds": 180,
        }
        reset = FreshContext(self.output, policy, env)
        reset.start(env.agent_deadline, 705)
        messages = [
            {"role": "system", "content": "system"},
            {"role": "user", "content": "task"},
        ]
        for n, (name, args) in enumerate(actions, 1):
            env.calls = n
            result = self.call(n, name, asynchronous=asynchronous, **args)
            call = {
                "type": "function",
                "id": str(n),
                "function": {"name": name, "arguments": json.dumps(args)},
            }
            reply = {"role": "assistant", "content": "", "tool_calls": [call]}
            observation = {
                "role": "tool",
                "tool_call_id": str(n),
                "content": json.dumps(result),
            }
            messages.extend([reply, observation])
            reset.completed_cycle(reply, [observation])
        proc = self.job.proc
        self.assertTrue(reset.before_query(messages, model))
        self.assertIs(self.job.proc, proc)
        self.assertEqual(env.calls, len(actions))
        self.assertEqual(len(reset.project(messages)), 3)
        archived = sorted(env.history_archive.glob("m[0-9]*.json"))
        self.assertEqual([json.loads(p.read_bytes()) for p in archived], messages[:-1])

    def test_reset_while_running_then_poll_and_cancel(self):
        self.reset_after(
            ("starter_bash", {"command": "wait"}),
            ("starter_job", {"handle": "starter-1"}),
        )
        terminal = self.output / "starter-terminal.json"
        self.assertFalse(terminal.exists())
        self.assertEqual(
            self.call(3, "starter_job", handle="starter-1")["starter_job"]["state"],
            "running",
        )
        self.call(4, "starter_job", handle="starter-1", cancel=True)
        job = json.loads(terminal.read_bytes())["job"]
        self.assertEqual(job["state"], "cancelled")
        self.assertTrue(job["quiescence"]["verified"])

    def test_reset_after_cancellation_keeps_terminal_receipt(self):
        self.reset_after(
            ("starter_bash", {"command": "wait"}),
            ("starter_job", {"handle": "starter-1", "cancel": True}),
        )
        terminal = self.output / "starter-terminal.json"
        original = terminal.read_bytes()
        self.assertEqual(
            self.call(3, "starter_job", handle="starter-1")["starter_job"],
            json.loads(original)["job"],
        )
        self.assertEqual(terminal.read_bytes(), original)

    def test_reset_after_completion_does_not_restart_job(self):
        self.reset_after(("starter_bash", {"command": "quick"}), asynchronous=False)
        self.assertEqual(self.job.terminal["state"], "finished")
        self.assertEqual(
            self.call(2, "starter_bash", command="again")["returncode"], -1
        )

    def test_history_rejects_unknown_starter_names(self):
        with self.assertRaisesRegex(ValueError, "Unsupported historical tool"):
            visible_message(
                {
                    "role": "assistant",
                    "tool_calls": [
                        {
                            "id": "a",
                            "type": "function",
                            "function": {"name": "starter_other", "arguments": "{}"},
                        }
                    ],
                }
            )

    def test_enrollment_and_control_arguments_are_restricted(self):
        for mode, expected in [
            ("off", []),
            ("sync", ["starter_bash"]),
            ("async", ["starter_bash", "starter_job"]),
        ]:
            self.assertEqual(
                [t["function"]["name"] for t in starter.tools(mode)], expected
            )
        for task, agent in [
            ("other", "worker"),
            ("query-optimize", "pi"),
            ("query-optimize", None),
        ]:
            with self.assertRaises(ValueError):
                profile.starter_flags("async", task, agent)
        for args in [
            {"handle": "pid"},
            {"handle": "starter-1", "wait_seconds": True},
            {"handle": "starter-1", "cancel": 1},
            {"handle": "starter-1", "wait_seconds": 661},
            {"handle": "starter-1", "cancel": True, "wait_seconds": 1},
        ]:
            with self.assertRaises(ValueError):
                self.action("starter_job", **args)
        for command in ["", "long" * 4, True, "a\0"]:
            with self.assertRaises(ValueError):
                self.action("starter_bash", command=command)

    def test_wait_partial_cancel_and_repeated_collection(self):
        self.addCleanup(self.job.close)
        self.assertEqual(
            self.call(1, "starter_job", handle="starter-1")["returncode"], -1
        )
        self.assertEqual(
            self.call(2, "starter_bash", command="wait")["starter_job"][
                "budget_seconds"
            ],
            15,
        )
        self.assertEqual(
            self.call(3, "starter_bash", command="again")["returncode"], -1
        )
        seen = self.call(4, "starter_job", handle="starter-1", wait_seconds=1)
        self.assertEqual(seen["output"], "working")
        self.assertIsNone(seen["returncode"])
        self.assertTrue(seen["truncated"])
        self.assertEqual(seen["starter_job"]["state"], "running")
        final = self.call(5, "starter_job", handle="starter-1", cancel=True)
        self.assertEqual(final["starter_job"]["state"], "cancelled")
        self.assertEqual(
            self.call(6, "starter_job", handle="starter-1")["starter_job"],
            final["starter_job"],
        )
        self.assertFalse(self.job.notice(self.output / "tool-007"))

    def test_return_once_on_unrelated_call_and_preserve_original_receipt(self):
        self.addCleanup(self.job.close)
        start = self.call(1, "starter_bash", command="quick")
        self.job.proc.wait(timeout=5)
        prefix = self.output / "tool-002"
        if start["starter_job"]["state"] == "running":
            notice = self.job.notice(prefix)
            self.assertEqual(notice["starter_job"]["returncode"], 7)
            self.assertEqual(
                json.loads(prefix.with_suffix(".starter.json").read_bytes()),
                notice["starter_job"],
            )
        self.assertFalse(self.job.notice(self.output / "tool-003"))
        self.assertEqual(
            json.loads((self.output / "tool-001.result.json").read_bytes()), start
        )

    def test_synchronous_result_and_deadline_reserve(self):
        self.addCleanup(self.job.close)
        self.assertEqual(
            self.call(1, "starter_bash", command="quick", available=0)["returncode"], -1
        )
        self.assertIsNone(self.job.proc)
        result = self.call(
            2, "starter_bash", command="quick", asynchronous=False, available=900
        )
        self.assertEqual(result["starter_job"]["budget_seconds"], 660)
        self.assertEqual((result["returncode"], result["output"]), (7, "result"))

    def test_teardown_and_missing_cleanup_evidence(self):
        self.call(1, "starter_bash", command="wait")
        self.job.close()
        self.assertEqual(self.job.terminal["state"], "cancelled")
        self.job = starter.Starter(self.env)
        self.job.launch("bad", 10)
        self.job.proc.wait(timeout=5)
        with self.assertRaises(UnsafeCleanup):
            self.job.close()
