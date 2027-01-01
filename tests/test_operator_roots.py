"""Exercise fresh-process operator settings and boundaries for relocated stores."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from harness_lab.delegation.package import profile_dependencies
from harness_lab.inference import serve_trial
from harness_lab.inference.registry import verify_weight
from harness_lab.operator import doctor
from harness_lab.runtime import host_policy, paths


class DedicatedGpuReadinessTests(unittest.TestCase):
    def test_only_explicit_offload_requires_residency(self):
        for args in (["--gpu-layers", "all"], ["-ngl", "49"], ["--n-gpu-layers=1"]):
            self.assertTrue(serve_trial.requests_gpu_layers(args))
        for args in (
            [],
            ["--gpu-layers", "auto"],
            ["--gpu-layers", "0"],
            ["-ngl=49", "--gpu-layers=0"],
        ):
            self.assertFalse(serve_trial.requests_gpu_layers(args))

    def test_server_process_alone_does_not_establish_gpu_use(self):
        with (
            patch.object(
                subprocess,
                "run",
                return_value=subprocess.CompletedProcess([], 0, "42\n", ""),
            ),
            patch.object(subprocess, "check_output", side_effect=["", "42\n", "99\n"]),
        ):
            with self.assertRaisesRegex(RuntimeError, "absent from NVIDIA"):
                host_policy.require_dedicated_idle(42, require_compute=True)
            host_policy.require_dedicated_idle(42, require_compute=True)
            with self.assertRaisesRegex(RuntimeError, "another inference server"):
                host_policy.require_dedicated_idle(42, require_compute=True)


class OperatorRootsTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()

    def test_fresh_process_agrees_on_stores_and_inherited_lease(self):
        experiment = self.root / "experiment"
        models = self.root / "weights"
        models.mkdir()
        code = """
import json
import os
from harness_lab.delegation import job
from harness_lab.inference.registry import REGISTRY
from harness_lab.observatory.server import DEFAULT_ROOT
from harness_lab.runtime import memory_scope, ollama, paths, protocol
from harness_lab.operator.doctor import prepare_storage

experiment = prepare_storage()
with ollama.gpu_experiment_lock() as lease:
    os.environ["BIG_MODELS_GPU_LOCK_FD"] = str(lease.fileno())
    fd = memory_scope.inherited_lock()
    assert os.path.samestat(os.fstat(fd), os.fstat(lease.fileno()))
    identity = paths.gpu_lease_identity(fd)
    assert identity == {"path": str(lease.name), "device": os.fstat(fd).st_dev,
                        "inode": os.fstat(fd).st_ino}
    os.close(fd)
    with ollama.gpu_experiment_lock() as child:
        assert os.path.samestat(os.fstat(child.fileno()), os.fstat(lease.fileno()))
    with (experiment / "unrelated").open("w") as other:
        os.environ["BIG_MODELS_GPU_LOCK_FD"] = str(other.fileno())
        try:
            with ollama.gpu_experiment_lock():
                raise AssertionError("accepted unrelated lock")
        except RuntimeError:
            pass
        try:
            memory_scope.inherited_lock()
        except RuntimeError:
            pass
        else:
            raise AssertionError("accepted unrelated lock")
    print(json.dumps(list(map(str, [job.STORE, job.SESSIONS, job.RUNS, protocol.RUNS_ROOT,
                                    DEFAULT_ROOT, REGISTRY, lease.name]))))
"""
        env = os.environ.copy()
        env.pop("BIG_MODELS_GPU_LOCK_FD", None)
        env.update(LOCAL_HARNESS_ROOT=str(experiment), BIG_MODELS_ROOT=str(models))
        result = subprocess.check_output(
            [sys.executable, "-S", "-c", code],
            env=env,
            cwd=Path(__file__).resolve().parents[1],
            text=True,
        )
        self.assertEqual(
            list(map(Path, json.loads(result))),
            [
                experiment / "delegation",
                experiment / "sessions",
                experiment / "runs",
                experiment / "runs",
                experiment / "runs",
                experiment / "registry/v1",
                models / "gpu-experiment.lock",
            ],
        )
        for child in ("sessions", "runs", "cache/uv"):
            self.assertTrue((experiment / child).is_dir())

    def test_new_protocol_needs_no_lock_selector(self):
        from harness_lab.runtime import protocol

        limits = protocol.load_protocol("mvp")
        limits.pop("gpu_lock", None)
        self.assertNotIn("gpu_lock", protocol.validate_protocol(limits))

    def test_original_mount_guard_and_escaping_child(self):
        other = {"returncode": 0, "stdout": "/dev/nvme0n1"}
        self.assertFalse(doctor.storage_mount_ok(paths.DEFAULT_LAB_ROOT, other))
        self.assertTrue(
            doctor.storage_mount_ok(
                paths.DEFAULT_LAB_ROOT, dict(other, stdout="slowdisk/bulk")
            )
        )
        self.assertFalse(doctor.storage_mount_ok(self.root, {"returncode": 1}))
        (self.root / "runs").symlink_to(self.root.parent, target_is_directory=True)
        with patch.object(doctor, "storage", return_value=(self.root, self.root, other)):
            with self.assertRaisesRegex(RuntimeError, "escapes"):
                doctor.prepare_storage()

    def test_config_defaults_and_invalid_explicit_roots(self):
        with patch.dict(os.environ, clear=True):
            self.assertEqual(
                paths.configured_root("LOCAL_HARNESS_ROOT", paths.DEFAULT_LAB_ROOT),
                paths.DEFAULT_LAB_ROOT,
            )
            for value in ("relative", "/", "/bulk/dlk", "/mnt/a/../b"):
                with (
                    self.subTest(value=value),
                    patch.dict(os.environ, LOCAL_HARNESS_ROOT=value),
                ):
                    with self.assertRaises(ValueError):
                        paths.configured_root(
                            "LOCAL_HARNESS_ROOT", paths.DEFAULT_LAB_ROOT
                        )

    def test_profile_locations_verify_target_and_draft_in_custom_store(self):
        def artifact(name):
            payload = name.encode()
            file = {
                "path": "model.gguf",
                "size": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest(),
            }
            record = {"id": name, "revision": "1" * 40, "files": [file]}
            directory = self.root / "models" / name / record["revision"]
            directory.mkdir(parents=True)
            (directory / file["path"]).write_bytes(payload)
            return record

        target = artifact("target")
        draft = artifact("draft")
        target["storage_root"] = str(paths.DEFAULT_LAB_ROOT)
        profile = {"artifact": target, "draft_artifact": draft, "server_args": []}

        with (
            patch.object(serve_trial, "MODELS_ROOT", self.root),
            patch.object(
                serve_trial,
                "verify_weight",
                side_effect=lambda *args, **kw: verify_weight(
                    *args, **kw, registry=self.root / "registry"
                ),
            ),
        ):
            verified = serve_trial.verify_profile_weights(profile, mode="full")
            self.assertEqual(set(verified), {"target", "draft"})
            file = draft["files"][0]
            path = serve_trial.weight_path(draft, file)
            path.write_bytes(b"wrong")
            with self.assertRaisesRegex(RuntimeError, "hash mismatch"):
                serve_trial.verify_profile_weights(profile, mode="full")
            path.unlink()
            path.symlink_to(self.root / "unrelated")
            for bad in (file, {"path": "../other"}, {"path": "/outside"}):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    serve_trial.weight_path(draft, bad)
            with self.assertRaisesRegex(ValueError, "Unknown model storage"):
                serve_trial.weight_path(
                    dict(target, storage_root="/elsewhere"), target["files"][0]
                )

        with patch.object(serve_trial, "MODELS_ROOT", paths.DEFAULT_MODELS_ROOT):
            self.assertTrue(
                serve_trial.weight_path(target, target["files"][0]).is_relative_to(
                    paths.DEFAULT_LAB_ROOT
                )
            )
            self.assertTrue(
                serve_trial.weight_path(draft, file).is_relative_to(
                    paths.DEFAULT_MODELS_ROOT
                )
            )

    def test_external_chat_template_is_bound_only_when_used(self):
        relative = Path("research/gpt-oss20b-admission-001/tool-template.jinja")
        template = str(paths.DEFAULT_LAB_ROOT / relative)
        pins = {template: "template digest", "/nix/store/other": "other digest"}
        freeze = {"runtime_dependencies": pins}
        self.assertEqual(
            profile_dependencies(freeze, {"server_args": []}),
            {"/nix/store/other": "other digest"},
        )
        with patch.object(paths, "LAB_ROOT", self.root):
            for args in (
                ["--chat-template-file", template],
                [f"--chat-template-file={template}"],
            ):
                profile = {"server_args": args}
                self.assertEqual(profile_dependencies(freeze, profile), pins)
                self.assertIn(
                    str(self.root / relative),
                    " ".join(serve_trial.resolved_server_args(profile)),
                )
                self.assertIn(template, " ".join(args))


class OperatorInstallTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.root / "source"
        self.source.mkdir()
        (self.source / "marker").write_text("first")
        self.env = dict(
            LOCAL_HARNESS_ROOT=str(self.root),
            BIG_MODELS_ROOT=str(self.root / "models"),
            HARNESS_LAB_SOURCE=str(self.source),
            HARNESS_LAB_OPERATOR="/nix/store/demo-operator",
        )
        self.command = [sys.executable, "-IBS", str(doctor.PROJECT / "nix/operator.py")]

    def test_concurrent_first_use_and_upgrade(self):
        with subprocess.Popen(self.command, env=self.env, stdout=subprocess.PIPE) as child:
            first = subprocess.check_output(self.command, env=self.env)
            self.assertEqual(child.communicate(timeout=10)[0], first)
            self.assertEqual(child.returncode, 0)
        directory = Path(first.decode().strip())
        self.assertEqual(directory.stat().st_mode & 0o777, 0o700)
        self.assertEqual(list(directory.parent.iterdir()), [directory])
        (directory / ".venv").mkdir()
        (self.source / "marker").write_text("second")
        self.env["HARNESS_LAB_OPERATOR"] += "-v2"
        second = Path(subprocess.check_output(self.command, env=self.env, text=True).strip())
        self.assertEqual((second / "marker").read_text(), "second")
        self.assertEqual((directory / "marker").read_text(), "first")
        self.assertTrue((directory / ".venv").is_dir())
        self.assertFalse((second / ".venv").exists())

    def test_missing_store_and_unsafe_or_incomplete_copy(self):
        def refuses(reason):
            result = subprocess.run(self.command, env=self.env, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(reason, result.stderr)

        with patch.dict(self.env, LOCAL_HARNESS_ROOT=str(self.root / "absent")):
            refuses("absent")
        parent = self.root / "operators"
        parent.symlink_to(self.source)
        refuses("operator-owned")
        parent.unlink()
        parent.mkdir()
        parent.chmod(0o777)
        refuses("Unsafe")
        parent.chmod(0o700)
        target = parent / "demo-operator"
        target.mkdir(mode=0o700)
        refuses(".lab-source")
        (target / ".lab-source").write_text("other")
        refuses("Wrong operator installation")
