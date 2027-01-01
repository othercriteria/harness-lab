"""Outer lifecycle proof with harmless CPU children; no model or service calls."""

import contextlib
import hashlib
import io
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from harness_lab.delegation import job as jobs
from harness_lab.delegation.artifacts import create_snapshot, encoded, export_candidate
from harness_lab.observatory import jobs as observe_jobs
from harness_lab.runtime import ollama as lifecycle


class DelegateJobTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.identifier = "a" * 32
        self.job = self.root / "jobs" / self.identifier
        (self.job / "events").mkdir(parents=True)
        jobs.atomic(
            self.job / "state.json",
            {
                "state": "accepted",
                "cleanup_verified": False,
                "submitted_monotonic": time.monotonic(),
                "owner": None,
                "run": str(self.root / "run"),
            },
        )

    def execute(self, code="pass", timeout=3, close=None, collect=None):
        return jobs.execute_owned(
            self.job,
            [sys.executable, "-I", "-S", "-c", code],
            timeout,
            None,
            close or (lambda: {"verified": True}),
            collect or (lambda: {"acceptance": "pending"}),
            shutdown_seconds=1,
        )

    def test_real_child_completion_keeps_acceptance_pending(self):
        result = self.execute()
        self.assertEqual(result["state"], "completed")
        self.assertTrue(result["cleanup_verified"])
        evidence = jobs.read(self.job / "result.json")
        self.assertEqual(evidence["acceptance"], "pending")
        self.assertFalse(evidence["applied"])
        child = jobs.read(self.job / "child.json")["pid"]
        self.assertFalse(lifecycle.live_group_members(child))

    def test_dispatch_records_only_explicit_classification(self):
        request = dict(
            package_id="b" * 64,
            session_id="2026-11-18-gpu-quiet-040",
            total_seconds=900,
            seed=1,
            idempotency_key="sample",
        )
        with self.assertRaisesRegex(ValueError, "classification"):
            jobs.validate_request({**request, "classification": "other"})
        jobs.validate_request({**request, "session_id": "2026-12-03-inkling-qualification-001"})
        for name in ("../2026-12-03-gpu-quiet-001", "2026-12-03-../x-001", "unrecorded"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "session"):
                jobs.validate_request({**request, "session_id": name})
        for kind in (None, "diagnostic_replay", "lifecycle_acceptance", "useful_work"):
            store = self.root / str(kind)
            payload = request if kind is None else {**request, "classification": kind}
            with (
                self.subTest(kind=kind),
                patch.dict(os.environ, LOCAL_HARNESS_HOST_PROFILE="dedicated"),
                patch.object(jobs, "STORE", store),
                patch.object(
                    lifecycle,
                    "gpu_experiment_lock",
                    return_value=contextlib.nullcontext(Mock()),
                ),
                patch.object(
                    jobs,
                    "verify_package",
                    return_value=(store, {"label": "job", "snapshot_id": "snapshot"}),
                ),
                patch.object(jobs, "require_quiet_session", return_value={}),
                patch.object(jobs.subprocess, "Popen", return_value=Mock(pid=os.getpid())),
            ):
                with self.assertRaises(TimeoutError):
                    jobs.submit(payload, store, latest_start=0)
                jobs.subprocess.Popen.assert_not_called()
                # Simulate an old traversable store. New records must still be private.
                for parent in (store, store / "jobs", store / "keys"):
                    parent.chmod(0o755)
                previous = os.umask(0)
                try:
                    admitted = jobs.submit(payload, store)
                finally:
                    os.umask(previous)
                created = store / "jobs" / admitted["job_id"]
                self.assertEqual(created.stat().st_mode & 0o777, 0o700)
                self.assertEqual((created / "request.json").stat().st_mode & 0o777, 0o600)
                key, = (store / "keys").glob("*.json")
                self.assertEqual(key.stat().st_mode & 0o777, 0o600)
                self.assertEqual(jobs.subprocess.Popen.call_args.kwargs["umask"], 0o077)
                # Lost acknowledgement. A closed admission window must still
                # allow lookup, without a second launch or refreshed deadline.
                same = jobs.submit(payload, store, latest_start=0)
                self.assertEqual(same["job_id"], admitted["job_id"])
                jobs.subprocess.Popen.assert_called_once()
                self.assertEqual(jobs.status(admitted["job_id"], store)["state"], "starting")
                receipt = store / "jobs" / admitted["job_id"] / "classification.json"
                if kind is None:
                    self.assertFalse(receipt.exists())
                else:
                    self.assertEqual(
                        jobs.read(receipt),
                        {
                            "job_id": admitted["job_id"],
                            "kind": kind,
                            "source": "dispatch",
                        },
                    )

    def test_real_child_deadline_reaps_owned_group(self):
        started = jobs.read(self.job / "state.json")["submitted_monotonic"]
        # Hold the dispatch clock at submission. The child wait uses real time.
        with patch.object(jobs, "time", SimpleNamespace(monotonic=lambda: started)):
            result = self.execute("import signal; signal.pause()", timeout=0.05)
        self.assertEqual(result["state"], "timed_out")
        self.assertTrue(result["cleanup_verified"])
        self.assertFalse(
            lifecycle.live_group_members(jobs.read(self.job / "child.json")["pid"])
        )

    def test_expired_deadline_before_launch(self):
        state = jobs.read(self.job / "state.json")
        state["submitted_monotonic"] = time.monotonic() - 10
        jobs.atomic(self.job / "state.json", state)
        close = Mock()
        result = self.execute(close=close)
        self.assertEqual(result["state"], "timed_out")
        self.assertTrue(result["cleanup_verified"])
        self.assertEqual(
            jobs.read(self.job / "closure.json"),
            {"verified": True, "not_launched": True},
        )
        self.assertFalse((self.job / "child.json").exists())
        self.assertFalse((self.job / "launch-intent.json").exists())
        close.assert_not_called()

    def test_real_child_can_cancel_worker_and_cleanup_is_verified(self):
        result = self.execute(
            "import os, signal, time; os.kill(os.getppid(), signal.SIGTERM); time.sleep(20)"
        )
        self.assertEqual(result["state"], "cancelled")
        self.assertFalse(
            lifecycle.live_group_members(jobs.read(self.job / "child.json")["pid"])
        )

    def test_precancel_does_not_launch_or_call_cleanup(self):
        jobs.atomic(self.job / "cancel.json", {"reason": "test"})
        close = Mock()
        result = self.execute(close=close)
        self.assertEqual(result["state"], "cancelled")
        self.assertFalse((self.job / "launch-intent.json").exists())
        close.assert_not_called()
        envelope = self.read_cli_result()["result"]
        self.assertIsNone(envelope["result"])
        self.assertIs(envelope["trial_evidence"]["model_request_recorded"], False)

    def test_uncertain_cleanup_latches_and_blocks_new_admission(self):
        close = Mock(side_effect=RuntimeError("missing receipt"))
        result = self.execute(close=close)
        self.assertEqual(result["state"], "recovery_required")
        self.assertFalse(result["cleanup_verified"])
        with self.assertRaisesRegex(RuntimeError, "recovery"):
            jobs.require_no_unclosed_jobs(self.root)
        with self.assertRaisesRegex(RuntimeError, "recovery"):
            lifecycle.require_delegation_closed(self.root / "jobs")

    def test_detached_worker_handoff_then_abandoned_launch(self):
        jobs.update(self.job, "accepted", owner_role="submitter", owner=None, label="test")
        with subprocess.Popen([sys.executable, "-c", "import sys; sys.stdin.read()"],
                              stdin=subprocess.PIPE) as child:
            assert child.stdin is not None
            try:
                identity = jobs.process_identity(child.pid)
                jobs.atomic(self.job / "starting-worker.json", identity)
                view = observe_jobs.projection("delegate-" + self.identifier, self.root)
                self.assertEqual(view["state"]["state"], "starting")
                self.assertEqual(view["state"]["owner"], identity)
                with patch.object(signal, "pidfd_send_signal") as send:
                    jobs.cancel(self.identifier, "during handoff", self.root)
                    send.assert_not_called()
                with self.assertRaisesRegex(RuntimeError, "still live"):
                    jobs.recover(self.identifier, self.root)
                with patch.object(jobs, "process_identity", side_effect=PermissionError):
                    hidden = jobs.status(self.identifier, self.root)
                    self.assertEqual(hidden["state"], "accepted")
                    self.assertEqual(hidden["owner_inspection"], "unavailable")
            finally:
                child.stdin.close()
        self.assertEqual(jobs.status(self.identifier, self.root)["state"], "recovery_required")
        jobs.update(self.job, "running", owner=jobs.process_identity(os.getpid()), owner_role="worker")
        self.assertEqual(jobs.status(self.identifier, self.root)["state"], "running")

    def test_missing_owner_is_uncertainty_not_success(self):
        result = jobs.status(self.identifier, self.root)
        self.assertEqual(result["state"], "recovery_required")
        self.assertEqual(result["recorded_state"], "accepted")

    def test_inaccessible_host_identity_is_not_reported_dead(self):
        jobs.update(self.job, "running", owner=jobs.process_identity(os.getpid()))
        with patch.object(
            jobs, "process_identity", side_effect=PermissionError("restricted proc")
        ):
            result = jobs.status(self.identifier, self.root)
            self.assertEqual(result["state"], "running")
            self.assertEqual(result["owner_inspection"], "unavailable")
            with self.assertRaisesRegex(RuntimeError, "inspection unavailable"):
                jobs.recover(self.identifier, self.root)

    def test_cancel_never_signals_submitter(self):
        jobs.update(
            self.job,
            "accepted",
            owner=jobs.process_identity(os.getpid()),
            owner_role="submitter",
        )
        with patch.object(signal, "pidfd_send_signal") as send:
            result = jobs.cancel(self.identifier, "test", self.root)
        send.assert_not_called()
        self.assertTrue(result["cancel_requested"])

    def test_cancel_during_owner_transition_rechecks_after_request(self):
        identity = jobs.process_identity(os.getpid())
        before = {"state": "starting", "owner_role": "starting_worker", "owner": identity}
        after = {**before, "owner_role": "worker", "state": "running"}
        with patch.object(jobs, "status", side_effect=[before, after]), patch.object(
            signal, "pidfd_send_signal"
        ) as send:
            result = jobs.cancel(self.identifier, "stop after handoff", self.root)
        send.assert_called_once()
        self.assertEqual(result["state"], "running")
        self.assertTrue((self.job / "cancel.json").exists())

    def test_wait_resumes_observing_the_same_job_after_a_local_timeout(self):
        clock = Mock()
        elapsed = 0.0

        def advance(seconds):
            nonlocal elapsed
            self.assertGreater(seconds, 0)
            elapsed += seconds

        clock.monotonic.side_effect = lambda: elapsed
        clock.sleep.side_effect = advance
        states = [
            {
                "job_id": self.identifier,
                "state": state,
                "cleanup_verified": state == "failed",
            }
            for state in ("starting", "preparing", "running", "cleaning", "failed")
        ]
        with (
            patch.object(jobs, "time", clock),
            patch.object(jobs, "status", side_effect=states) as status,
        ):
            first = jobs.wait(self.identifier, 1.25, self.root)
            self.assertEqual(
                first, {"wait_reason": "wait_timeout", "status": states[2]}
            )
            self.assertEqual(elapsed, 1.25)
            second = jobs.wait(self.identifier, 5, self.root)
            self.assertEqual(
                second, {"wait_reason": "terminal_clean", "status": states[-1]}
            )
            self.assertEqual(elapsed, 2.25)
        for call in status.call_args_list:
            self.assertEqual(call.args, (self.identifier, self.root))

    def test_wait_immediate_outcomes_take_precedence_over_deadline(self):
        for state, cleanup, reason in (
            ("completed", True, "terminal_clean"),
            ("timed_out", True, "terminal_clean"),
            ("cancelled", True, "terminal_clean"),
            ("failed", False, "operator_attention"),
            ("completed", None, "operator_attention"),
            ("recovery_required", False, "operator_attention"),
            ("running", False, "wait_timeout"),
        ):
            record = {
                "job_id": self.identifier,
                "state": state,
                "cleanup_verified": cleanup,
            }
            with (
                self.subTest(state=state, cleanup=cleanup),
                patch.object(jobs, "status", return_value=record) as status,
                patch.object(jobs.time, "sleep") as sleep,
            ):
                self.assertEqual(
                    jobs.wait(self.identifier, 0, self.root),
                    {"wait_reason": reason, "status": record},
                )
                status.assert_called_once()
                sleep.assert_not_called()

    def test_wait_cli_reads_the_existing_status_without_mutating_the_store(self):
        jobs.update(
            self.job, "completed", cleanup_verified=True, job_id=self.identifier
        )

        def files():
            return {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}

        before = files()
        output = io.StringIO()
        with (
            patch.object(sys, "argv", ["delegate_job.py", "wait", self.identifier]),
            patch.object(jobs, "job_path", return_value=self.job),
            contextlib.redirect_stdout(output),
        ):
            jobs.main()
        self.assertEqual(
            json.loads(output.getvalue()),
            {
                "wait_reason": "terminal_clean",
                "status": jobs.status(self.identifier, self.root),
            },
        )
        self.assertEqual(files(), before)

    def test_wait_cli_rejects_invalid_timeout_before_observing(self):
        for operation, value in (
            ("wait", "-1"),
            ("wait", "nan"),
            ("wait", "inf"),
            ("status", "0"),
        ):
            with (
                self.subTest(operation=operation, value=value),
                patch.object(
                    sys,
                    "argv",
                    ["delegate_job.py", operation, self.identifier, "--timeout", value],
                ),
                patch.object(jobs, "status") as status,
                contextlib.redirect_stderr(io.StringIO()),
            ):
                with self.assertRaises(SystemExit) as error:
                    jobs.main()
                self.assertEqual(error.exception.code, 2)
                status.assert_not_called()

    def test_old_boot_owner_is_not_signalled_even_if_pid_tuple_matches(self):
        identity = jobs.process_identity(os.getpid()) | {"boot_id": "previous-boot"}
        jobs.update(self.job, "running", owner=identity, owner_role="worker")
        with patch.object(signal, "pidfd_send_signal") as send:
            jobs.cancel(self.identifier, "stale owner", self.root)
        send.assert_not_called()
        self.assertFalse(jobs.live(identity))

    def test_recovery_before_launch_needs_fresh_lease(self):
        with patch.object(
            lifecycle, "gpu_experiment_lock", return_value=contextlib.nullcontext()
        ) as lock:
            result = jobs.recover(self.identifier, self.root)
        lock.assert_called_once_with(recovering_delegation=True)
        self.assertEqual(result["state"], "failed")
        self.assertTrue(result["cleanup_verified"])
        self.assertTrue(jobs.read(self.job / "closure.json")["not_launched"])

    def test_recovery_requires_the_admitting_host(self):
        jobs.update(self.job, "running", session_restoration={"operator_host": "other"})
        with patch.object(lifecycle, "gpu_experiment_lock") as lock:
            with self.assertRaisesRegex(ValueError, "host that admitted"):
                jobs.recover(self.identifier, self.root)
        lock.assert_not_called()

    def test_live_owner_cannot_be_recovered(self):
        jobs.update(self.job, "running", owner=jobs.process_identity(os.getpid()))
        with patch.object(lifecycle, "gpu_experiment_lock") as lock:
            with self.assertRaisesRegex(RuntimeError, "still live"):
                jobs.recover(self.identifier, self.root)
        lock.assert_not_called()

    def test_recovery_preserves_precommit_result_and_reconciles_state(self):
        jobs.atomic(
            self.job / "result.json",
            {"execution_state": "completed", "result": {"artifact": "retained"}},
        )
        with patch.object(
            lifecycle, "gpu_experiment_lock", return_value=contextlib.nullcontext()
        ):
            state = jobs.recover(self.identifier, self.root)
        self.assertEqual(state["state"], "failed")
        self.assertEqual(
            jobs.read(self.job / "result.json")["execution_state"], "failed"
        )
        self.assertEqual(
            jobs.read(self.job / "result.json")["result"], {"artifact": "retained"}
        )
        self.assertEqual(
            jobs.read(self.job / "pre-recovery-result.json")["execution_state"],
            "completed",
        )

    def test_recovery_persists_request_evidence_before_trace_is_removed(self):
        run = self.root / ("delegate-" + self.identifier)
        trial = run / jobs.TRIAL_PATH
        trial.mkdir(parents=True)
        request = trial / "request-001.request.json"
        jobs.atomic(request, {"messages": []})
        jobs.atomic(self.job / "launch-intent.json", {})
        jobs.update(self.job, "running", run=str(run))
        with (
            patch.object(jobs, "RUNS", self.root),
            patch.object(jobs, "closure", return_value={"verified": True}),
            patch.object(
                lifecycle, "gpu_experiment_lock", return_value=contextlib.nullcontext()
            ),
        ):
            jobs.recover(self.identifier, self.root)
        request.unlink()
        envelope = self.read_cli_result()["result"]
        self.assertIs(envelope["trial_evidence"]["model_request_recorded"], True)
        self.assertIsNone(envelope["trial_evidence"]["clean_agent_completion"])
        self.assertEqual(envelope["execution_state"], "failed")

    def test_shared_gate_blocks_experiments_after_os_lock_is_free(self):
        original = lifecycle.require_delegation_closed
        with patch.object(
            lifecycle,
            "require_delegation_closed",
            side_effect=lambda: original(self.root / "jobs"),
        ):
            with self.assertRaisesRegex(RuntimeError, "recovery"):
                with lifecycle.gpu_experiment_lock(self.root):
                    self.fail("uncertain job admitted a fresh experiment")
            with lifecycle.gpu_experiment_lock(self.root, recovering_delegation=True):
                pass

    def receipts(self):
        run = self.root / "run"
        for path, record in {
            "background/summary.json": {"restored": True},
            "voice/result.json": {"states_verified": True},
            "ollama/result.json": {"service_unchanged": True},
            "memory/cleanup.json": {"verified": True},
            "experiment/summary.json": {"server_stopped": True, "client_stopped": True},
            "experiment/trial-00-delegated-task/summary.json": {},
            "experiment/trial-00-delegated-task/tool-001.invocation.json": {
                "unit": "owned.scope"
            },
            "experiment/trial-00-delegated-task/tool-001.cleanup.json": {
                "unit": "owned.scope",
                "verified": True,
                "owned_process_reaped": True,
            },
        }.items():
            target = run / path
            target.parent.mkdir(parents=True, exist_ok=True)
            jobs.atomic(target, record)
        return run

    def test_closure_binds_each_invocation_and_trial(self):
        run = self.receipts()
        self.assertTrue(jobs.closure(run)["verified"])
        receipt = run / "experiment/trial-00-delegated-task/tool-001.cleanup.json"
        original = receipt.read_bytes()
        receipt.unlink()
        with self.assertRaises(FileNotFoundError):
            jobs.closure(run)
        receipt.write_bytes(original)
        record = json.loads(original)
        jobs.atomic(receipt, record | {"unit": "different.scope"})
        with self.assertRaisesRegex(RuntimeError, "cleanup unverified"):
            jobs.closure(run)
        receipt.write_bytes(original)
        jobs.atomic(receipt.parent / "summary.json", {"unsafe_cleanup": "lost scope"})
        with self.assertRaisesRegex(RuntimeError, "unsafe cleanup"):
            jobs.closure(run)

    def test_dedicated_closure_requires_memory_and_owned_cleanup(self):
        run = self.receipts()
        jobs.atomic(run / "host-policy.json", {"host_profile": "dedicated", "managed_services": []})
        (run / "background/summary.json").unlink()
        self.assertTrue(jobs.closure(run, "dedicated")["verified"])
        with self.assertRaises(FileNotFoundError):
            jobs.closure(run, "skaia")
        jobs.atomic(run / "memory/cleanup.json", {"verified": False})
        with self.assertRaisesRegex(RuntimeError, "Incomplete lifecycle"):
            jobs.closure(run, "dedicated")

    def test_missing_experiment_summary_is_not_success(self):
        run = self.receipts()
        (run / "experiment/summary.json").unlink()
        with self.assertRaises(FileNotFoundError):
            jobs.closure(run)

    def test_missing_trial_result_needs_scope_closure_and_every_tool_receipt(self):
        run = self.receipts()
        (run / "experiment/trial-00-delegated-task/summary.json").unlink()
        with self.assertRaisesRegex(RuntimeError, "whole-scope"):
            jobs.closure(run)
        jobs.atomic(
            run / "memory/cleanup.json",
            {"verified": True, "cgroup_empty_or_absent": True},
        )
        with self.assertRaisesRegex(RuntimeError, "whole-scope"):
            jobs.closure(run)
        jobs.atomic(run / "memory/launch.json", {"unit": "owned.scope"})
        jobs.atomic(run / "memory/scope-start.json", {
            "properties": {"values": {"Id": "other.scope", "ControlGroup": "/a/other.scope"}}
        })
        with self.assertRaisesRegex(RuntimeError, "whole-scope"):
            jobs.closure(run)
        jobs.atomic(run / "memory/scope-start.json", {
            "properties": {"values": {"Id": "owned.scope", "ControlGroup": "/a/owned.scope"}}
        })
        self.assertTrue(jobs.closure(run)["verified"])
        for population in ("path_unobserved", "unreadable", "populated"):
            jobs.atomic(run / "memory/cleanup.json", {
                "verified": True, "cgroup_population": population, "cgroup_empty_or_absent": None,
            })
            with self.assertRaisesRegex(RuntimeError, "whole-scope"):
                jobs.closure(run)
        jobs.atomic(run / "memory/cleanup.json", {
            "verified": True, "cgroup_population": "absent", "cgroup_empty_or_absent": True,
        })
        evidence = jobs.closure(run)
        self.assertTrue(evidence["verified"])
        self.assertFalse(evidence["trial_results_complete"])
        (run / "experiment/trial-00-delegated-task/tool-001.cleanup.json").unlink()
        with self.assertRaises(FileNotFoundError):
            jobs.closure(run)

    def collection_fixture(self):
        package = self.root / "package"
        package.mkdir()
        source = self.root / "source"
        source.mkdir()
        (source / "guide.md").write_text("before")
        create_snapshot(source, ["guide.md"], ["guide.md"], package / "source")
        public = package / "runtime/tasks/delegated-task/public"
        public.mkdir(parents=True)
        (public / "task.md").write_text("Improve guide")
        run = self.root / ("delegate-" + self.identifier)
        trial = run / "experiment/trial-00-delegated-task"
        workspace = trial / "workspaces/final"
        workspace.mkdir(parents=True)
        (workspace / "guide.md").write_text("after")
        (workspace / "task.md").write_text("Improve guide")
        artifact = export_candidate(
            package / "source", workspace, self.root / "sealed", brief=b"Improve guide"
        )
        summary = {
            "clean_agent_completion": True,
            "final_workspace": str(workspace),
            "verification": {
                "artifact_sha256": hashlib.sha256(encoded(artifact)).hexdigest()
            },
        }
        jobs.atomic(trial / "summary.json", summary)
        jobs.atomic(trial / "request-001.request.json", {"messages": []})
        return package, run, workspace

    def test_read_summary_travels_with_the_worker_result(self):
        package, run, _ = self.collection_fixture()
        path = run / "experiment/trial-00-delegated-task/summary.json"
        usage = {"enabled": True, "direct_reads": 0, "eligible_repeats": 0}
        jobs.atomic(path, {**jobs.read(path), "read_usage": usage})
        self.assertEqual(jobs.collect(self.job, package, run)["read_usage"], usage)

    def test_check_evidence_must_match_exported_artifact(self):
        package, run, workspace = self.collection_fixture()
        result = jobs.collect(self.job, package, run)
        self.assertEqual(result["artifact"]["changed_files"], 1)
        self.assertNotIn("changes", result["artifact"])
        self.assertEqual(result["acceptance"], "pending")
        otherjob = self.root / "other-job"
        otherjob.mkdir()
        (workspace / "guide.md").write_text("unverified replacement")
        with self.assertRaisesRegex(ValueError, "different artifact"):
            jobs.collect(otherjob, package, run)
        self.assertFalse((otherjob / "artifact").exists())

    def read_cli_result(self):
        output = io.StringIO()
        with (
            patch.object(sys, "argv", ["delegate_job.py", "result", self.identifier]),
            patch.object(jobs, "job_path", return_value=self.job),
            patch.object(jobs, "RUNS", self.root),
            contextlib.redirect_stdout(output),
        ):
            jobs.main()
        return json.loads(output.getvalue())

    def collect_terminal(self, refuse):
        package, run, workspace = self.collection_fixture()
        summary = run / jobs.TRIAL_PATH / "summary.json"
        if refuse:
            (workspace / "scratch.md").write_text("scratch probe")
        with patch.object(jobs, "RUNS", self.root):
            self.execute(
                close=lambda: {
                    "verified": True,
                    "receipts": {str(summary): jobs.sha(summary)},
                },
                collect=lambda: jobs.collect(self.job, package, run),
            )
        envelope = self.read_cli_result()["result"]
        self.assertEqual(envelope, jobs.read(self.job / "result.json"))
        self.assertEqual(
            envelope["trial_evidence"],
            {
                "trial": str(summary.parent),
                "model_request_recorded": True,
                "summary_sha256": jobs.sha(summary),
                "clean_agent_completion": True,
            },
        )
        self.assertTrue(envelope["cleanup_verified"])
        return envelope

    def test_refused_export_retains_execution_only(self):
        envelope = self.collect_terminal(refuse=True)
        self.assertEqual(envelope["execution_state"], "failed")
        self.assertIn("unapproved paths", envelope["error"])
        self.assertIsNone(envelope["result"])
        self.assertFalse((self.job / "artifact").exists())

    def test_successful_export_retains_both_bindings(self):
        envelope = self.collect_terminal(refuse=False)
        self.assertEqual(envelope["execution_state"], "completed")
        result = envelope["result"]
        self.assertEqual(
            result["summary_sha256"], envelope["trial_evidence"]["summary_sha256"]
        )
        self.assertEqual(
            result["artifact"]["manifest_sha256"],
            jobs.sha(self.job / "artifact/artifact.json"),
        )

    def test_legacy_interrupted_request_read_via_cli_and_observatory(self):
        jobs.update(self.job, "failed", label="interrupted")
        run = self.root / ("delegate-" + self.identifier)
        trial = run / jobs.TRIAL_PATH
        trial.mkdir(parents=True)
        jobs.atomic(trial / "request-001.request.json", {"messages": []})
        jobs.atomic(
            self.job / "closure.json",
            {"verified": True, "missing_trial_summaries": [str(trial)]},
        )
        old = {
            "execution_state": "failed",
            "error": "Worker interrupted",
            "cleanup_verified": True,
        }
        jobs.atomic(self.job / "result.json", old)
        expected = {
            "trial": str(trial),
            "model_request_recorded": True,
            "clean_agent_completion": None,
            "summary_sha256": None,
        }
        self.assertEqual(
            self.read_cli_result()["result"], {**old, "trial_evidence": expected}
        )
        self.assertEqual(
            observe_jobs.projection(run.name, self.root, self.root)["result"][
                "trial_evidence"
            ],
            expected,
        )
        self.assertEqual(jobs.read(self.job / "result.json"), old)

    def test_direct_child_cleanup_failure_cannot_be_overruled_by_receipts(self):
        with patch.object(
            lifecycle,
            "run_owned",
            side_effect=lifecycle.OwnedCleanupFailed("group survived"),
        ):
            result = self.execute()
        self.assertEqual(result["state"], "recovery_required")
        self.assertFalse(result["cleanup_verified"])


if __name__ == "__main__":
    unittest.main()
