import os
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

from harness_lab.delegation import session


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, LOCAL_HARNESS_HOST_PROFILE="skaia"))
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(session.job, "SESSIONS", self.root))
        self.enterContext(
            patch.object(session.ollama, "gpu_experiment_lock", side_effect=nullcontext)
        )
        self.enterContext(patch.object(session, "require_idle"))
        self.identifier = "2026-12-07-receiver-001"
        self.groups = {
            "voice": session.VOICE,
            "background": session.background.UNITS[:3],
        }
        self.states = {
            u: ["active", "running"] for group in self.groups.values() for u in group
        }
        self.states[session.background.UNITS[-1]] = ["inactive", "dead"]
        self.enterContext(
            patch.object(session, "observe", side_effect=lambda: self.states.copy())
        )
        self.control = self.enterContext(
            patch.object(session, "control", side_effect=self.change)
        )

    def change(self, group, action):
        for unit in self.groups[group]:
            self.states[unit] = (
                ["active", "running"] if action == "start" else ["inactive", "dead"]
            )

    def test_probe_open_duplicate_and_retry_close(self):
        self.change("background", "stop")
        self.assertEqual(session.operate("probe")["would_gate"], ["voice"])
        self.control.assert_not_called()
        session.operate("open", self.identifier)
        with self.assertRaisesRegex(RuntimeError, "still owned"):
            session.operate("open", "2026-12-07-receiver-002")
        receipt = session.operate("close", self.identifier)
        self.assertTrue(receipt["restored"])
        self.assertEqual(receipt, session.operate("close", self.identifier))
        self.assertEqual(
            [c.args for c in self.control.call_args_list],
            [("voice", "stop"), ("voice", "start")],
        )

    def test_partial_stop_restores_entry_state(self):
        original = self.states.copy()

        def interrupt(group, action):
            self.change(group, action)
            if (group, action) == ("voice", "stop"):
                raise RuntimeError("control lost its reply")

        self.control.side_effect = interrupt
        with self.assertRaisesRegex(RuntimeError, "lost its reply"):
            session.operate("open", self.identifier)
        self.assertEqual(self.states, original)
        receipt = self.root / self.identifier / "restoration-verification.json"
        self.assertTrue(session.job.read(receipt)["restored"])

    def test_interrupted_restore_can_resume_from_a_new_caller(self):
        original = self.states.copy()
        session.operate("open", self.identifier)

        def fail_once(group, action):
            if (group, action) == ("background", "start"):
                raise RuntimeError("temporary control failure")
            self.change(group, action)

        self.control.side_effect = fail_once
        with self.assertRaisesRegex(RuntimeError, "temporary control failure"):
            session.operate("close", self.identifier)
        directory = self.root / self.identifier
        self.assertFalse((directory / "restoration-verification.json").exists())
        self.assertEqual(
            session.job.read(directory / "active.json")["status"], "restoring"
        )
        self.control.side_effect = self.change
        with patch.dict(os.environ, LOCAL_HARNESS_HOST_PROFILE="dedicated"):
            self.assertTrue(session.operate("close", self.identifier)["restored"])
        self.assertEqual(self.states, original)

    def test_dedicated_session_binds_profile_and_closes_with_changed_config(self):
        self.enterContext(
            patch.dict(os.environ, LOCAL_HARNESS_HOST_PROFILE="dedicated")
        )
        self.enterContext(patch.object(session.host_policy, "dedicated_device"))
        idle = self.enterContext(
            patch.object(session.host_policy, "require_dedicated_idle")
        )
        session.observe.side_effect = AssertionError("inspected Skaia services")
        session.operate("open", self.identifier)
        self.assertEqual(
            session.job.require_quiet_session(self.identifier)["host_profile"],
            "dedicated",
        )
        self.assertTrue(idle.called)
        with patch.dict(os.environ, LOCAL_HARNESS_HOST_PROFILE="skaia"):
            with self.assertRaisesRegex(ValueError, "differs"):
                session.job.require_quiet_session(self.identifier)
            self.assertEqual(session.operate("close", self.identifier)["after"], {})
        self.control.assert_not_called()

    def test_dedicated_preflight_observes_competitors_and_requires_one_gpu(self):
        from subprocess import CompletedProcess

        policy = session.host_policy
        self.enterContext(
            patch.dict(os.environ, LOCAL_HARNESS_HOST_PROFILE="dedicated")
        )
        with patch.object(policy.subprocess, "check_output", return_value=""):
            with self.assertRaisesRegex(RuntimeError, "one inspectable"):
                session.operate("probe")
        for compute_rows, servers in [("9\n", ""), ("", "12\n"), ("[N/A]\n", "")]:
            with (
                self.subTest(compute_rows=compute_rows, servers=servers),
                patch.object(
                    policy.subprocess,
                    "check_output",
                    side_effect=["GPU-123\n", compute_rows],
                ),
                patch.object(
                    policy.subprocess,
                    "run",
                    return_value=CompletedProcess([], 0 if servers else 1, servers),
                ),
                self.assertRaisesRegex(RuntimeError, "another inference server"),
            ):
                session.operate("open", self.identifier)
        self.control.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [])

    def test_cpu_or_invalid_policy_cannot_acquire_gpu(self):
        for value in ("cpu", "typo"):
            with (
                self.subTest(value=value),
                patch.dict(os.environ, LOCAL_HARNESS_HOST_PROFILE=value),
            ):
                with self.assertRaises(ValueError):
                    session.operate("open", self.identifier)
        session.ollama.gpu_experiment_lock.assert_not_called()

    def test_unconfigured_caller_can_restore_a_historical_plan(self):
        self.change("background", "stop")
        session.operate("open", self.identifier)
        path = self.root / self.identifier / "restoration-plan.json"
        plan = session.job.read(path)
        del plan["host_profile"]
        session.job.atomic(path, plan)
        self.control.reset_mock()
        session.ollama.gpu_experiment_lock.reset_mock()
        with patch.dict(os.environ):
            del os.environ["LOCAL_HARNESS_HOST_PROFILE"]
            for action in ("probe", "open"):
                with self.assertRaisesRegex(ValueError, "Export LOCAL_HARNESS_HOST_PROFILE"):
                    session.operate(action, self.identifier)
            self.control.assert_not_called()
            session.ollama.gpu_experiment_lock.assert_not_called()
            receipt = session.operate("close", self.identifier)
        self.control.assert_called_once_with("voice", "start")
        self.assertTrue(receipt["restored"])
        self.assertEqual(receipt["host_profile"], "skaia")

    def test_busy_lock_and_invalid_id_cannot_change_services(self):
        with self.assertRaises(ValueError):
            session.operate("open", "../invalid")
        session.ollama.gpu_experiment_lock.assert_not_called()
        with patch.object(
            session.ollama, "gpu_experiment_lock", side_effect=BlockingIOError
        ):
            with self.assertRaises(BlockingIOError):
                session.operate("open", self.identifier)
        self.control.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [])
