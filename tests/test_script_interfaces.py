"""Exercise filename entry points from an operator's working directory."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from harness_lab.runtime.protocol import profiles, protocols, tasks
from harness_lab.runtime.sources import copy_package

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


class ScriptInterfaceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cwd = Path(temp.name)

    def invoke(self, name, *args, host=None):
        env = os.environ.copy()
        if host is None:
            env.pop("LOCAL_HARNESS_HOST_PROFILE", None)
        else:
            env["LOCAL_HARNESS_HOST_PROFILE"] = host
        return subprocess.run(
            [sys.executable, "-EBS", SCRIPTS / name, *args],
            cwd=self.cwd,
            # No service, GPU or external binary is needed for these commands.
            env=env
            | {
                "PATH": str(self.cwd),
                "LOCAL_HARNESS_ROOT": str(self.cwd / "store"),
                "BIG_MODELS_ROOT": str(self.cwd / "weights"),
                "BIG_MODELS_GPU_LOCK_FD": "123",
            },
            text=True,
            capture_output=True,
            timeout=10,
        )

    def test_stage_distinguishes_missing_store_from_unknown_job(self):
        root = self.cwd / "store"
        dest = self.cwd / "staged"
        for path, reason in (
            (root, "Experiment store"),
            (root / "delegation", "Delegation store"),
            (None, "Job " + "a" * 32 + " not found"),
        ):
            with self.subTest(reason=reason):
                result = self.invoke("delegate_stage.py", "a" * 32, dest)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(reason, result.stderr)
                self.assertIn(str(root), result.stderr)
                self.assertNotIn("state.json", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.assertFalse(dest.exists())
                if path is not None:
                    self.assertFalse(path.exists())
                    path.mkdir()

    def test_lab_subcommand_help_comes_from_owning_parser(self):
        for command, expected in (
            ("observe", "--harbor"),
            ("registry", "verify"),
            ("compare-recipes", "--profile"),
            ("results", "--report"),
            ("session", "probe"),
            ("pilot", "--prefix-warmup-request"),
            ("prefix", "--profile"),
            ("doctor", "--probe-package-network"),
        ):
            with self.subTest(command=command):
                result = self.invoke("lab.py", command, "--help")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(f"lab.py {command}", result.stdout)
                self.assertIn(expected, result.stdout)

    def test_standalone_copy_can_load_the_launchers_it_captures(self):
        # No imports from the checkout or installed packages can mask an
        # omitted module. Exercise the lazy subcommands as well as lab --help.
        frozen = self.cwd / "frozen"
        scripts = frozen / "scripts"
        scripts.mkdir(parents=True)
        copy_package(SCRIPTS.parent, frozen)
        # Harbor shares this reader but has no launcher in scripts/.
        harbor = subprocess.run(
            [sys.executable, "-EBS", "-c", "import harness_lab.observatory.harbor"],
            cwd=frozen, capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(harbor.returncode, 0, harbor.stderr)
        # Only run known commands. Local scratch files may also live in scripts/.
        shutil.copyfile(SCRIPTS / "harness_lab.py", scripts / "harness_lab.py")
        for name in (
            "analyze_resource_allocation", "check_docs_spacing", "check_fixtures",
            "check_observatory_node", "delegate_job", "delegate_landing", "delegate_stage",
            "export_issue_context", "gpu_lease", "guarded_host", "lab", "launch_pilot",
            "observe", "prefix_warmup", "progress_inspect", "run_trial", "serve_trial",
            "with_background_released", "with_dedicated_gpu", "with_memory_scope",
            "with_ollama_released", "with_speech_released",
        ):
            with self.subTest(entry=name):
                entry = scripts / f"{name}.py"
                shutil.copyfile(SCRIPTS / entry.name, entry)
                result = self.invoke(entry, "--help")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("usage:", result.stdout)
        for name in ("doctor", "session", "registry", "compare-recipes", "observe", "results"):
            with self.subTest(command=name):
                result = self.invoke(scripts / "lab.py", name, "--help")
                self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(list(self.cwd.iterdir()), [frozen])

    def test_renderer_check_refuses_symlink_before_creating_output(self):
        alias = self.cwd / "alias"
        alias.symlink_to(self.cwd, target_is_directory=True)
        result = self.invoke(
            "check_observatory_node.py", "--candidate", alias,
            "--baseline", self.cwd, "--output", "unused", "--assertion", "witness",
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("physical directory", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertFalse((self.cwd / "unused").exists())

    def test_bad_store_is_a_diagnostic_even_during_import(self):
        result = subprocess.run(
            [sys.executable, "-EBS", SCRIPTS / "lab.py", "doctor"],
            cwd=self.cwd, text=True, capture_output=True, timeout=10,
            env={"LOCAL_HARNESS_ROOT": "relative", "PATH": str(self.cwd)},
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("lab: LOCAL_HARNESS_ROOT", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_compare_recipes_without_weights_services_or_host_profile(self):
        def compare(*args):
            return self.invoke("lab.py", "compare-recipes", *args)

        frame = compare(
            "--profile", "swift-inkling-iq4nl-b13171-32k-dspark-n7",
            "--protocol", "ceiling-frame-ink-60-v1",
        )
        self.assertEqual(frame.returncode, 0, frame.stderr)
        self.assertIn("Exact server matches (2)", frame.stdout)
        self.assertIn("recipe_id=apprentice-swift-32k-dspark7-v2", frame.stdout)
        self.assertIn("recipe_id=apprentice-swift-32k-dspark7-v3", frame.stdout)
        self.assertIn("'--sleep-idle-seconds', '-1'", frame.stdout)
        self.assertIn("protocol.preloop_recovery <unset> -> true", frame.stdout)
        self.assertIn("protocol.deduplicate_file_reads false -> true", frame.stdout)
        self.assertIn('protocol.python_test_library "hypothesis" -> <unset>', frame.stdout)
        sqlite = compare("--task", "sqlite-migrations-core-guided-v8")
        self.assertEqual(sqlite.returncode, 0, sqlite.stderr)
        self.assertIn("Exact server matches (0)", sqlite.stdout)
        self.assertIn("server.backend_revision", sqlite.stdout)
        self.assertIn("'draft-mtp', '--spec-draft-n-max', '2'] -> []", sqlite.stdout)
        self.assertIn("protocol.reasoning_budget_tokens 2048 -> <unset>", sqlite.stdout)
        self.assertEqual(list(self.cwd.iterdir()), [])

    def test_compare_recipes_rejects_unresolved_or_ambiguous_source(self):
        for args, reason in (
            (["--task", "missing"], "Unknown rung"),
            (["--profile", "missing"], "Unknown server profile"),
            (["--task", "release-channel", "--protocol", "mvp"], "selected protocol"),
            (["--profile", "gemma4-12b-b12966-16k", "--protocol", "ceiling-frame-ink-60-v1"],
             "Server context differs"),
        ):
            with self.subTest(args=args):
                result = self.invoke("lab.py", "compare-recipes", *args)
                self.assertEqual(result.returncode, 2)
                self.assertIn(reason, result.stderr)
                self.assertNotIn("Traceback", result.stderr)

    def test_catalogs_are_opt_in_and_match_the_command(self):
        recipes = SCRIPTS.parent / "configs/ladder-recipes-v2.json"
        ladder = json.loads(recipes.read_text())
        for command, kind, expected in (
            ("ladder", "task", list(ladder["tasks"])),
            ("pilot", "profile", profiles()),
            ("pilot", "task", tasks()),
            ("pilot", "protocol", protocols()),
        ):
            with self.subTest(command=command, kind=kind):
                result = self.invoke("lab.py", command, f"--list-{kind}s")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.splitlines(), expected)
        self.assertFalse((self.cwd / "store").exists())

    def test_invalid_selection_points_to_the_matching_list(self):
        for entry, args, kind in (
            ("lab.py", ["ladder"], "task"),
            ("lab.py", ["pilot", "--profile"], "profile"),
            ("lab.py", ["pilot", "--tasks", "config-overlay"], "task"),
            ("lab.py", ["pilot", "--protocol"], "protocol"),
            ("launch_pilot.py", ["--profile"], "profile"),
            ("serve_trial.py", ["--tasks"], "task"),
            ("run_trial.py", ["--protocol"], "protocol"),
        ):
            with self.subTest(entry=entry, args=args):
                result = self.invoke(entry, *args, "typo")
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertLess(len(result.stderr), 1200)
                self.assertIn(f"unknown {kind} 'typo'", result.stderr)
                self.assertIn(f"--list-{kind}s", result.stderr.splitlines()[-1])

    def test_preview_needs_explicit_gpu_policy_but_no_gpu_or_setup(self):
        for args, task in (
            (["ladder", "frame-decoder-focused"], "frame-decoder-focused"),
            (["pilot", "--profile", "qwen36-instruct"], "config-overlay"),
        ):
            with self.subTest(command=args[0]):
                preview = [
                    *args,
                    "--seeds",
                    "23301",
                    "23302",
                    "--output",
                    "store/runs/preview",
                    "--dry-run",
                ]
                missing = self.invoke("lab.py", *preview)
                self.assertEqual(missing.returncode, 2, missing.stderr)
                self.assertLess(len(missing.stderr), 1000)
                self.assertIn("LOCAL_HARNESS_HOST_PROFILE=dedicated", missing.stderr)
                self.assertIn("LOCAL_HARNESS_HOST_PROFILE=skaia", missing.stderr)
                cpu = self.invoke("lab.py", *preview, host="cpu")
                self.assertEqual(cpu.returncode, 2, cpu.stderr)
                self.assertIn("GPU", cpu.stderr)
                result = self.invoke("lab.py", *preview, host="dedicated")
                self.assertEqual(result.returncode, 0, result.stderr)
                plan = json.loads(result.stdout)
                self.assertEqual(Path(plan[1]).name, "with_dedicated_gpu.py")
                self.assertIn("--require-inherited-gpu-lock", plan)
                self.assertEqual(plan[plan.index("--tasks") + 1], task)
                start = plan.index("--seeds") + 1
                self.assertEqual(plan[start : start + 2], ["23301", "23302"])
                self.assertEqual("--prefix-warmup-request" in plan, args[0] == "ladder")
                if args[0] == "ladder":
                    warm = Path(plan[plan.index("--prefix-warmup-request") + 1])
                    self.assertEqual(warm.name, "current-prefix.json")
                self.assertFalse((self.cwd / "store").exists())

    def test_unconfigured_checkout_explains_setup_and_allows_preview(self):
        scripts = self.cwd / "scripts"
        scripts.mkdir()
        for name in ("lab.py", "harness_lab.py"):
            (scripts / name).write_bytes((SCRIPTS / name).read_bytes())
        (self.cwd / "harness_lab").symlink_to(SCRIPTS.parent / "harness_lab")
        args = [
            scripts / "lab.py",
            "pilot",
            "--profile",
            "qwen36-instruct",
            "--output",
            "store/runs/preview",
        ]
        result = self.invoke(*args, host="dedicated")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("lab.py setup", result.stderr)
        self.assertIn("--dry-run", result.stderr)
        preview = self.invoke(*args, "--dry-run", host="dedicated")
        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertFalse((self.cwd / "store").exists())

    def test_session_id_guidance_precedes_gpu_setup(self):
        for action in ("open", "close"):
            with self.subTest(action=action):
                help_text = self.invoke("lab.py", "session", action, "--help")
                self.assertEqual(help_text.returncode, 0, help_text.stderr)
                self.assertIn("YYYY-MM-DD-label-001", help_text.stdout)
                result = self.invoke("lab.py", "session", action, "2026-12-18-test-374b")
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn("YYYY-MM-DD-label-001", result.stderr)
                self.assertIn("exactly three digits", result.stderr)
        self.assertFalse((self.cwd / "store").exists())
        self.assertFalse((self.cwd / "weights").exists())

    def test_job_options_belong_to_their_operation(self):
        result = self.invoke("delegate_job.py", "cancel", "--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--reason", result.stdout)
        self.assertNotIn("--timeout", result.stdout)
        result = self.invoke("delegate_job.py", "status", "unused", "--reason", "mistake")
        self.assertEqual(result.returncode, 2)
        self.assertIn("unrecognized arguments", result.stderr)

    def test_relative_campaign_with_incomplete_trial(self):
        trial = self.cwd / "store/runs/campaign/experiment/trial-001"
        trial.mkdir(parents=True)
        (trial / "summary.json").write_text('{"success": false}')
        (trial.parent / "summary.json").write_text(
            json.dumps({"trials": [{"path": str(trial)}]})
        )
        result = self.invoke(
            "lab.py", "results", "store/runs/campaign", "--report", "summary.json"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads((self.cwd / "summary.json").read_text())
        self.assertEqual(len(report["campaigns"]), 1)
        (row,) = report["campaigns"][0]["trials"]
        self.assertIsNone(row["task_wall_seconds"])
        self.assertIsNone(row["parent_process_wall_seconds"])
        self.assertIn("trial-001", result.stdout)
        self.assertIn("task=unrecorded", result.stdout)

    def test_help_without_model_dependencies_or_lease(self):
        for name in ("run_trial.py", "gpu_lease.py"):
            with self.subTest(name=name):
                result = self.invoke(name, "--help")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("usage:", result.stdout)
        for args in ((), ("--",)):
            with self.subTest(args=args):
                result = self.invoke("gpu_lease.py", *args)
                self.assertEqual(result.returncode, 2)
                self.assertIn("supply a command", result.stderr)
        self.assertFalse((self.cwd / "weights").exists())
