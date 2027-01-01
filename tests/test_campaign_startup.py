"""Exercise the campaign entry points with public config and synthetic host state."""

import contextlib
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from harness_lab.inference import registry as model_registry
from harness_lab.inference import serve_trial
from harness_lab.runtime import campaign as launch_pilot
from harness_lab.runtime import trial
from harness_lab.runtime.control import DeadlineExceeded, RunCancelled
from harness_lab.runtime.sources import copy_package, manifest


class ClientWaitTests(unittest.TestCase):
    def test_short_child_is_reaped_during_wait_with_its_exit_status(self):
        command = [sys.executable, "-I", "-S", "-c", "raise SystemExit(7)"]
        with subprocess.Popen(command) as client:
            serve_trial.wait_for_client_or_next_check(client)
            self.assertEqual(client.returncode, 7)

    def test_live_child_yields_to_next_guard_after_one_interval(self):
        command = [sys.executable, "-I", "-S", "-c", "import time; time.sleep(30)"]
        with subprocess.Popen(command) as client:
            try:
                started = time.monotonic()
                serve_trial.wait_for_client_or_next_check(client)
                self.assertGreaterEqual(time.monotonic() - started, 0.95)
                self.assertIsNone(client.poll())
            finally:
                client.kill()

    def test_cancellation_and_outer_deadline_propagate_during_wait(self):
        for error in (RunCancelled, DeadlineExceeded):
            with self.subTest(error=error):
                client = Mock()
                client.wait.side_effect = error
                with self.assertRaises(error):
                    serve_trial.wait_for_client_or_next_check(client)
                client.wait.assert_called_once_with(timeout=1)


class CampaignStartupTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, LOCAL_HARNESS_HOST_PROFILE="skaia"))
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.campaign = self.root / "campaign"
        self.args = ["lab", "--profile", "qwen36-instruct", "--tasks", "config-overlay"]

    def plan(self, extra):
        buffer = io.StringIO()
        argv = [*self.args, "--output", str(self.campaign), "--dry-run", *extra]
        with (
            patch.object(launch_pilot, "RUNS_ROOT", self.root),
            patch.object(sys, "argv", argv),
            patch.object(os, "execv", side_effect=AssertionError("unexpected launch")),
            contextlib.redirect_stdout(buffer),
        ):
            launch_pilot.main()
        self.assertFalse(self.campaign.exists())
        # Each owner receives its own arguments followed by -- and its child.
        layers = {}
        args = json.loads(buffer.getvalue())
        while "--" in args:
            end = args.index("--")
            layers[Path(args[1]).stem] = args[2:end]
            args = args[end + 1 :]
        layers[Path(args[1]).stem] = args[2:]
        return layers

    def test_dedicated_campaign_wraps_the_same_memory_guard(self):
        with patch.dict(os.environ, LOCAL_HARNESS_HOST_PROFILE="dedicated"):
            layers = self.plan([])
        self.assertIn("with_dedicated_gpu", layers)
        self.assertIn("--require-inherited-gpu-lock", layers["with_memory_scope"])
        self.assertIn("--whole-command-global-guard", layers["with_memory_scope"])
        self.assertFalse({"with_speech_released", "with_background_released", "with_ollama_released"} & layers.keys())

    def test_warmup_budget_is_reserved_once_outside_scored_trials(self):
        request = self.root / "initial.json"
        request.write_text(
            json.dumps(
                {
                    "messages": [
                        {"role": "system", "content": "Implement the task."},
                        {"role": "user", "content": "Public task"},
                    ]
                }
            )
        )
        seeds = ["--seeds", "7", "8"]
        cold = self.plan(seeds)
        warm = self.plan([*seeds, "--prefix-warmup-request", str(request)])
        self.assertEqual(
            list(warm),
            [
                "with_background_released",
                "with_speech_released",
                "with_ollama_released",
                "with_memory_scope",
                "serve_trial",
            ],
        )
        timeouts = []
        for wrapper in list(warm)[:-1]:
            seconds = int(warm[wrapper][warm[wrapper].index("--command-timeout") + 1])
            cold_seconds = int(
                cold[wrapper][cold[wrapper].index("--command-timeout") + 1]
            )
            self.assertEqual(seconds - cold_seconds, 150)
            timeouts.append(seconds)
        self.assertTrue(all(a > b for a, b in zip(timeouts, timeouts[1:])))
        self.assertIn("--whole-command-global-guard", warm["with_memory_scope"])
        self.assertIn("--require-inherited-gpu-lock", warm["with_memory_scope"])
        self.assertEqual(
            warm["serve_trial"][-5:],
            ["--seeds", "7", "8", "--prefix-warmup-request", str(self.campaign / "inputs/fixed-prefix.json")],
        )

    def test_current_warmup_reserves_the_same_time_and_is_mutually_exclusive(self):
        warm = self.plan(["--warm-current-prefix"])
        self.assertEqual(
            warm["serve_trial"][-2:],
            ["--prefix-warmup-request", str(self.campaign / "inputs/current-prefix.json")],
        )
        cold = self.plan([])
        for wrapper in list(warm)[:-1]:
            i = warm[wrapper].index("--command-timeout") + 1
            self.assertEqual(int(warm[wrapper][i]) - int(cold[wrapper][i]), 150)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.plan(["--warm-current-prefix", "--prefix-warmup-request", "stale.json"])

    def test_launch_manifest_binds_packaged_sources(self):
        project = self.root / "checkout"
        for name in ("scripts", "configs", "harness_lab"):
            (project / name).mkdir(parents=True)
        for name in ("configs/servers.json", "configs/pilot.json"):
            shutil.copyfile(launch_pilot.PROJECT / name, project / name)
        selected = ["config-overlay", "ttl-cache", "config-overlay"]
        for task in ("config-overlay", "ttl-cache", "unrelated-task"):
            fixture = project / "tasks" / task
            for subdir in ("public", "private", "__pycache__"):
                (fixture / subdir).mkdir(parents=True)
            (fixture / "task.json").write_text(json.dumps({"id": task, "split": "development"}))
            (fixture / "public/task.md").write_text(task)
            (fixture / "private/secret.txt").write_text("private " + task)
            (fixture / "__pycache__/stale.pyc").touch()
        for name in ("uv.lock", "flake.lock", "pyproject.toml"):
            (project / name).touch()
        package = project / "harness_lab"
        (package / "runtime-files.txt").write_text("__init__.py\nprobe.py\n")
        (package / "__init__.py").touch()
        (package / "probe.py").write_bytes(b"VALUE = 42\n")
        (package / "unlisted.py").touch()
        argv = [*self.args[:-1], *selected, "--output", str(self.campaign)]
        with (
            patch.object(launch_pilot, "PROJECT", project),
            patch.object(launch_pilot, "RUNS_ROOT", self.root),
            patch.object(sys, "argv", argv),
            patch.object(os, "execv") as launch,
        ):
            launch_pilot.main()
        launch.assert_called_once()
        command = json.loads((self.campaign / "command.json").read_bytes())
        index = command.index("--tasks")
        self.assertEqual(command[index + 1 : index + 1 + len(selected)], selected)
        files = json.loads((self.campaign / "inputs.json").read_bytes())["files"]
        self.assertEqual(files["harness_lab/probe.py"], hashlib.sha256(b"VALUE = 42\n").hexdigest())
        self.assertNotIn("harness_lab/unlisted.py", files)
        expected = {
            f"tasks/{task}/{name}"
            for task in selected
            for name in ("task.json", "public/task.md", "private/secret.txt")
        }
        self.assertEqual({p for p in files if p.startswith("tasks/")}, expected)
        inputs = self.campaign / "inputs"
        self.assertEqual(
            {p.relative_to(inputs).as_posix() for p in (inputs / "tasks").rglob("*") if p.is_file()},
            expected,
        )
        for name in expected:
            self.assertEqual(files[name], hashlib.sha256((project / name).read_bytes()).hexdigest())

    def test_guard_records_crossing_before_launch_and_closes_campaign(self):
        mib = 2**20

        def sample(at, growth, full_us):
            return {
                "available": 128 * 2**30,
                "monotonic": at,
                "swap_out_bytes": 500 * mib + growth,
                "memory_pressure_total_us": {"full": full_us},
            }

        before = sample(100, 0, 1_000_000)
        boundary = sample(102, 128 * mib, 1_040_000)
        over = sample(107, 128 * mib + 4096, 1_090_000)

        self.campaign.mkdir()
        (self.campaign / "inputs.json").write_text('{"files":{}}')
        experiment = self.campaign / "experiment"
        registry = self.root / "registry"
        argv = [*self.args, "--output", str(experiment)]

        def simulate_hashing(profile, *, mode, guard):
            guard()
            self.fail("crossing the cumulative swap limit must stop hashing")

        with (
            patch.object(serve_trial, "RUNS_ROOT", self.root),
            patch.object(serve_trial, "campaign_inputs", return_value="a" * 64),
            patch.object(sys, "argv", argv),
            patch.dict(os.environ, BIG_MODELS_GPU_LOCK_FD="synthetic"),
            patch.object(
                serve_trial.lifecycle,
                "gpu_experiment_lock",
                return_value=contextlib.nullcontext(),
            ),
            patch.object(
                serve_trial,
                "resources",
                side_effect=[before, boundary, over, dict(over)],
            ),
            patch.object(
                serve_trial, "local_json", return_value={"models": []}
            ) as local,
            patch.object(
                serve_trial, "verify_profile_weights", side_effect=simulate_hashing
            ) as verify,
            patch.object(
                serve_trial.subprocess,
                "Popen",
                side_effect=AssertionError("unexpected process"),
            ),
            patch.object(
                serve_trial,
                "record_campaign",
                side_effect=lambda path: model_registry.record_campaign(path, registry),
            ),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(serve_trial.main(), 1)
        verify.assert_called_once()
        local.assert_called_once()
        observations = [
            json.loads(line)
            for line in (experiment / "telemetry.jsonl").read_text().splitlines()
        ]
        self.assertEqual(
            [row["swap_out_growth_bytes"] for row in observations],
            [128 * mib, 128 * mib + 4096],
        )
        self.assertEqual(
            [row["interval_full_memory_stall_percent"] for row in observations], [2, 1]
        )
        summary = json.loads((experiment / "summary.json").read_bytes())
        self.assertIn("swap-out guard", summary["error"]["message"])
        self.assertFalse(summary["completed"])
        self.assertTrue(summary["client_stopped"] and summary["server_stopped"])
        receipt = json.loads((experiment / "registry-receipt.json").read_bytes())
        evidence = json.loads(Path(receipt["observation"]).read_bytes())
        self.assertEqual(evidence["stage"], "startup")
        self.assertEqual(evidence["trials"], [])


class CampaignBindingTests(unittest.TestCase):
    task = "release-channel"
    protocol = "ceiling-release-ink-30-v1"

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.checkout = self.root / "checkout"
        self.checkout.mkdir()
        self.source = launch_pilot.PROJECT
        for name in ("scripts", "configs", "tasks/" + self.task):
            shutil.copytree(self.source / name, self.checkout / name)
        for name in ("uv.lock", "flake.lock", "pyproject.toml"):
            shutil.copyfile(self.source / name, self.checkout / name)
        copy_package(self.source, self.checkout)
        self.enterContext(patch.dict(os.environ, LOCAL_HARNESS_HOST_PROFILE="dedicated"))
        self.enterContext(patch.object(launch_pilot, "PROJECT", self.checkout))
        self.enterContext(patch.object(launch_pilot, "RUNS_ROOT", self.root))

    def capture(self, name, *options):
        output = self.root / name
        argv = [
            "pilot", "--profile", "swift-inkling-iq4nl-b13171-32k-dspark-n7",
            "--tasks", self.task, "--protocol", self.protocol, "--output", str(output), *options,
        ]
        with patch.object(sys, "argv", argv), patch.object(os, "execv") as launch:
            launch_pilot.main()
        self.assertEqual(output.stat().st_mode & 0o777, 0o700)
        command = json.loads((output / "command.json").read_bytes())
        launch.assert_called_once_with(command[0], command)
        self.assertEqual(command[0], str(self.checkout / ".venv/bin/python"))
        scripts = output / "inputs/scripts"
        self.assertIn(str(scripts / "serve_trial.py"), command)
        for arg in command:
            if arg.endswith(".py"):
                self.assertEqual(Path(arg).parent, scripts)
        return output, command

    def test_cold_campaign_ignores_unrelated_grader_but_detects_snapshot_edits(self):
        cold, command = self.capture("cold")
        self.assertNotIn("--prefix-warmup-request", command)
        (self.checkout / "harness_lab/task_graders/tabreport.py").write_text("unrelated edit")
        control, _ = self.capture("control")
        self.assertEqual((control / "inputs.json").read_bytes(), (cold / "inputs.json").read_bytes())

        inputs = cold / "inputs"
        experiment = cold / "experiment"
        with self.assertRaisesRegex(ValueError, "captured inputs"):
            serve_trial.campaign_inputs(experiment, None)
        with patch.object(serve_trial, "PROJECT", inputs):
            digest = serve_trial.campaign_inputs(experiment, None)
            self.assertEqual(
                serve_trial.client_command("run_trial.py", digest),
                [sys.executable, str(inputs / "scripts/run_trial.py")],
            )
            (inputs / "harness_lab/task_graders/release_channel.py").write_text("broken snapshot")
            with self.assertRaisesRegex(ValueError, "changed before"):
                serve_trial.client_command("run_trial.py", digest)
            with self.assertRaisesRegex(ValueError, "differ from their manifest"):
                serve_trial.campaign_inputs(experiment, None)

    def test_catalog_provenance_is_outside_campaign_and_trial_identity(self):
        configs = self.checkout / "configs"
        servers = configs / "servers.json"
        catalog = json.loads(servers.read_bytes())

        def identities(name):
            output, _ = self.capture(name)
            inputs = output / "inputs"
            source = json.loads((output / "config-source.json").read_bytes())
            self.assertEqual(source["source_catalog_sha256"], manifest(configs)["sha256"])
            self.assertEqual(source["protocol"], self.protocol)
            selected = source["profile"]
            self.assertEqual(
                json.loads((inputs / "configs/servers.json").read_bytes()),
                {selected: catalog[selected]},
            )
            (output / "experiment").mkdir(exist_ok=True)
            with patch.object(trial, "PROJECT", inputs):
                trial.freeze(output / "experiment", inputs / "tasks" / self.task, task_name=self.task)
            return [
                json.loads((directory / "inputs.json").read_bytes())["sha256"]
                for directory in (output, output / "experiment")
            ]

        original = identities("original")
        catalog["unrelated"] = {"note": "new profile"}
        servers.write_text(json.dumps(catalog))
        (configs / "protocols/unused.json").write_text("{}")
        self.assertEqual(identities("unrelated"), original)
        protocol = configs / f"protocols/{self.protocol}.json"
        protocol.write_bytes(protocol.read_bytes() + b"\n")
        campaign, attempt = identities("selected")
        self.assertNotEqual(campaign, original[0])
        self.assertNotEqual(attempt, original[1])

    def test_unqualified_selections_keep_entire_catalog(self):
        for tasks, protocol in (
            ([self.task], "mvp"),
            ([self.task, "config-overlay"], self.protocol),
            (["config-overlay"], self.protocol),
        ):
            with self.subTest(tasks=tasks, protocol=protocol):
                output = self.root / ("-".join(tasks) + protocol)
                (output / "inputs").mkdir(parents=True)
                launch_pilot.capture_configs(Mock(tasks=tasks, protocol=protocol), output)
                self.assertEqual(manifest(output / "inputs/configs"), manifest(self.checkout / "configs"))
                self.assertFalse((output / "config-source.json").exists())

    def test_saved_prefix_and_repeated_trials_survive_checkout_edits(self):
        request = self.root / "request.json"
        original = b'{"messages":[{"role":"system","content":"S"},{"role":"user","content":"U"}]}'
        request.write_bytes(original)
        warm, command = self.capture("warm", "--prefix-warmup-request", str(request), "--seeds", "7", "8")
        saved = Path(command[command.index("--prefix-warmup-request") + 1])
        request.unlink()
        self.assertEqual(saved.read_bytes(), original)

        inputs = warm / "inputs"
        self.enterContext(patch.object(serve_trial, "PROJECT", inputs))
        experiment = warm / "experiment"
        for wrong in (request, None):
            with self.assertRaisesRegex(ValueError, "warm-up request"):
                serve_trial.campaign_inputs(experiment, wrong)
        digest = serve_trial.campaign_inputs(experiment, saved)
        self.assertEqual(
            serve_trial.client_command("prefix_warmup.py", digest),
            [sys.executable, str(inputs / "scripts/prefix_warmup.py")],
        )

        changes = [
            "harness_lab/task_graders/release_channel.py",
            "tasks/release-channel/private/cases.json",
            "tasks/release-channel/public/task.md",
            f"configs/protocols/{self.protocol}.json",
            "scripts/run_trial.py",
        ]
        for seed in (7, 8):
            for name in changes:
                (self.checkout / name).write_text(f"broken checkout {seed}")
            python, launcher = serve_trial.client_command("run_trial.py", digest)
            # Resolve imports from the actual launcher, with no installed Lab.
            for listing, expected in (
                ("--list-tasks", self.task),
                ("--list-protocols", self.protocol),
            ):
                catalog = subprocess.check_output(
                    [python, "-EBS", launcher, listing], cwd=self.checkout, timeout=10
                )
                self.assertEqual(catalog.decode().splitlines(), [expected])
            dest = experiment / str(seed)
            dest.mkdir(parents=True)
            with patch.object(trial, "PROJECT", Path(launcher).parents[1]):
                frozen = trial.freeze(dest, inputs / "tasks" / self.task, task_name=self.task)
            for name in changes:
                path = name.replace("tasks/release-channel/", "task/")
                self.assertEqual((frozen / path).read_bytes(), (self.source / name).read_bytes())
