"""Host-only controls for the Harbor Worker stop protocol."""

import json
import socket
import tempfile
import threading
import unittest
from importlib import import_module
from pathlib import Path

from harness_lab.runtime.control import MaintainerStop

control = import_module("examples.harbor-terminus.maintainer")


class StopTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.trial = Path(temp.name) / "trial-a"
        self.root = self.trial / "agent/worker"
        self.root.mkdir(parents=True)

    def request(self, attempt, reason="No change after tool 12"):
        return control.inspect_attempt(
            self.trial, attempt=attempt, by="test maintainer", reason=reason
        )

    def test_inspection_stale_id_repeat_and_closed_attempt(self):
        with control.active_attempt(self.root) as owner:
            status = control.inspect_attempt(self.trial)
            self.assertEqual(status["state"], "active")
            token = status["attempt"]
            with self.assertRaises(ValueError):
                self.request("old")
            for invalid in ("  ", "new\nline", "x" * 513):
                with self.assertRaises(ValueError):
                    self.request(token, invalid)
            owner.check()
            first = self.request(token)
            self.assertEqual(first["state"], "requested")
            self.assertEqual(first, self.request(token, "replacement"))
            with self.assertRaises(MaintainerStop) as stopped:
                owner.check()
            self.assertEqual(stopped.exception.receipt["attempt"], token)
            self.assertIn("observed_at", stopped.exception.receipt)
        self.assertEqual(self.request(token)["state"], "closed")
        (self.root / "outcome.json").write_text('{"exit_status":"MaintainerStopped"}')
        self.assertEqual(self.request(token)["state"], "stopped")

    def test_no_stop_after_release_or_for_another_trial(self):
        with control.active_attempt(self.root) as owner:
            token = owner.info["attempt"]
            other = self.root.parents[2] / "trial-b/agent/worker"
            other.mkdir(parents=True)
            with control.active_attempt(other) as second:
                with self.assertRaises(ValueError):
                    self.request(second.info["attempt"])
                self.request(token)
                second.check()
        self.trial = other.parents[1]
        self.assertIsNone(self.request(second.info["attempt"])["request"])
        self.assertFalse(second.path.exists())

    def test_interrupt_only_the_watched_socket(self):
        a, b = socket.socketpair()
        c, d = socket.socketpair()
        with a, b, c, d, control.active_attempt(self.root) as owner:
            a.settimeout(3)
            with self.assertRaises(MaintainerStop), owner.watch(a):
                self.request(owner.info["attempt"])
                if not a.recv(1):
                    raise ConnectionError("disconnected")
            c.sendall(b"x")
            self.assertEqual(d.recv(1), b"x")

    def test_concurrent_requests_preserve_one_decision(self):
        with control.active_attempt(self.root) as owner:
            results = []

            def request(i):
                results.append(self.request(owner.info["attempt"], f"reason {i}"))

            threads = [threading.Thread(target=request, args=(i,)) for i in range(4)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            self.assertEqual(len(results), 4)
            self.assertEqual(results, [results[0]] * 4)

    def test_host_guard_requires_explicit_closed_scope_and_ungraded_trial(self):
        from harness_lab.observatory.harbor import HarborSource, reward_status

        config = self.trial / "config.json"
        config.write_text(
            json.dumps(
                {"trial_name": self.trial.name, "trials_dir": str(self.trial.parent)}
            )
        )
        scope = self.trial.parent / "memory-result.json"
        data = {
            "passed": False,
            "failure": {"type": "WholeCommandGlobalGuardExceeded"},
            "cleanup": {"verified": False},
            "whole_command_global_guard": {
                "trigger": {"reasons": [{"limit": "maximum_swap_out_mib"}]}
            },
        }

        def attribute():
            scope.write_text(json.dumps(data))
            return control.record_guard(
                self.trial, scope, "operator", "saw guard", "containers checked"
            )

        with self.assertRaises(ValueError):
            attribute()
        data["cleanup"]["verified"] = True
        recorded = attribute()
        self.assertEqual(recorded, attribute())
        source = HarborSource(self.trial.parent)
        for root in [self.root, self.root.parent]:
            summary = source.trace_summary(root)
            self.assertEqual(summary["host_guard"], recorded)
            self.assertEqual(reward_status(summary), "missing")
            self.assertIsNone(summary["upstream_reward"])
        config.write_text(config.read_text() + "\n")
        self.assertFalse(source.trace_summary(self.root))
        (self.trial / "result.json").write_text('{"reward_valid":true}')
        with self.assertRaises(ValueError):
            attribute()
