"""Register and verify Worker packages in a temporary store with inert dependencies."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from harness_lab.delegation import package as packages
from harness_lab.delegation.artifacts import create_snapshot, load_snapshot
from harness_lab.delegation.prepare import prepare

ROOT = Path(__file__).resolve().parents[1]


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def json_bytes(value):
    return json.dumps(value).encode()


class ReadRecipeTests(unittest.TestCase):
    def test_shared_mini_pin_replaces_only_upstream_worker_modules(self):
        from harness_lab.runtime.protocol import MINI_VERSION, WORKER_HARNESS

        registry = json.loads((ROOT / "configs/delegate-recipes-v1.json").read_bytes())
        pin = registry["mini_runtime"]
        mini = packages.read_pinned(ROOT / pin["path"], pin["sha256"])
        self.assertEqual(mini["version"], MINI_VERSION)
        self.assertIn("context/full.py", mini["files"])
        for recipe in packages.catalog(ROOT):
            with self.subTest(recipe=recipe["id"]):
                _, limits, freeze = packages.pinned_inputs(ROOT, recipe)
                self.assertEqual(limits["coding_harness"], WORKER_HARNESS)
                old = json.loads((ROOT / recipe["runtime_freeze"]).read_bytes())
                keep = {k: v for k, v in old["runtime_dependencies"].items()
                        if "/site-packages/minisweagent/" not in k}
                prefix = next(k for k in old["runtime_dependencies"] if "/minisweagent/" in k)
                prefix = prefix.split("/minisweagent/")[0] + "/minisweagent/"
                expected = keep | {prefix + k: v for k, v in mini["files"].items()}
                self.assertEqual(freeze, old | {"runtime_dependencies": expected})

    def test_delegate_recipe_cannot_supply_request_controls(self):
        entry = packages.catalog(ROOT)[0]
        for sampling in (None, {"messages": []}, {"seed": 7}):
            server = {entry["profile"]: {"sampling": sampling}}
            with self.subTest(sampling=sampling), patch.object(
                packages, "read_pinned", side_effect=[server, {}, {}]
            ), self.assertRaisesRegex(ValueError, "Sampling"):
                packages.pinned_inputs(ROOT, entry)

    def test_swift_streaming_matches_harbor_without_changing_existing_pins(self):
        from harness_lab.inference import recovery_policy as recovery
        from harness_lab.runtime.protocol import validate_protocol

        recipes = {row["id"]: row for row in packages.catalog(ROOT)}
        swift = "apprentice-swift-32k-dspark7-"
        entry = recipes[swift + "v3"]
        name = entry["profile"]
        server, current, freeze = packages.pinned_inputs(ROOT, entry)
        previous, old, pins = packages.pinned_inputs(ROOT, recipes[swift + "v2"])
        self.assertEqual((previous, pins), (server, freeze))
        policy = recovery.loop_limits(name, recovery.loop_policy("worker", name))
        self.assertTrue(policy["preloop_recovery"])
        self.assertTrue(policy["inline_reasoning_repetition"])
        self.assertEqual(policy["paragraph_repetition_min_copies"], 3)
        for limits in (current, old):
            limits.pop("protocol")
            limits.pop("status")
        self.assertEqual(current, old | policy)
        self.assertFalse(set(old) & policy.keys())
        validate_protocol(dict(current))
        for bad in (dict(preloop_recovery=1), dict(paragraph_repetition_min_copies=2),
                    dict(interrupt_repeated_reasoning=False)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_protocol(current | bad)

        self.assertEqual(recovery.accounting_args(name, server, True), ["--sleep-idle-seconds", "-1"])
        self.assertEqual(recovery.accounting_args(name, server, False), [])
        unsafe = server | {"server_args": [*server["server_args"], "--parallel=2"]}
        with patch.object(packages, "read_pinned", side_effect=[{name: unsafe}, current, freeze]):
            with self.assertRaisesRegex(ValueError, "single-slot"):
                packages.pinned_inputs(ROOT, entry)

    def test_glimmer_effort_pair_only_changes_template_effort(self):
        catalog = {entry["id"]: entry for entry in packages.catalog(ROOT)}
        variants = []
        for effort in ("low", "medium"):
            recipe = catalog[f"apprentice-glimmer15-32k-{effort}-dflash7-v1"]
            server, limits, freeze = packages.pinned_inputs(ROOT, recipe)
            args = server["server_args"]
            index = args.index("--chat-template-kwargs") + 1
            self.assertEqual(json.loads(args[index]), {"reasoning_effort": effort})
            args.pop(index)
            variants.append((server, limits, freeze))
        self.assertEqual(*variants)

    def test_read_reuse_variants_only_change_read_policy(self):
        registry = json.loads((ROOT / "configs/delegate-recipes-v1.json").read_bytes())
        recipes = {entry["id"]: entry for entry in registry["recipes"]}
        self.assertEqual(len(recipes), len(registry["recipes"]))
        for name in (
            "swift-32k-dspark7", "qwen4-32k-dogfood", "daisy-32k-dogfood",
            "coder-32k-cpu31", "inkling-iq4nl-64k-dspark2-ub512-128req",
        ):
            with self.subTest(name=name):
                variants = []
                for version in ("v1", "v2"):
                    entry = recipes[f"apprentice-{name}-{version}"].copy()
                    path = ROOT / entry.pop("protocol_path")
                    self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), entry.pop("protocol_sha256"))
                    entry.pop("id")
                    entry.pop("qualification")
                    policy = json.loads(path.read_bytes())
                    self.assertIs(policy.pop("deduplicate_file_reads"), version == "v2")
                    policy.pop("protocol")
                    policy.pop("status")
                    variants.append((entry, policy))
                self.assertEqual(*variants)


class PackageRegistrationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.project = self.root / "harness"
        self.repo = self.root / "assigned-repository"
        self.store = self.root / "store"
        for name in [
            "uv.lock",
            "flake.lock",
            "pyproject.toml",
            "scripts/driver.py",
            "configs/agent.json",
            "configs/python-test-libraries.json",
        ]:
            put(self.project / name, b"{}")
        launcher = self.project / ".venv/bin/python"
        freeze = {
            "runtime_dependencies": {str(launcher): put(launcher, b"inert launcher")}
        }
        # Exercise the real protocol loader with the same structured handoff and checkpoint policy as Worker.
        registry = json.loads((ROOT / "configs/delegate-recipes-v1.json").read_bytes())
        recipe = next(
            entry
            for entry in registry["recipes"]
            if entry["id"] == "apprentice-qwen-32k-v1"
        )
        protocol = json.loads((ROOT / recipe["protocol_path"]).read_bytes())
        protocol.update(
            behavioral_gate="cli-state-v1", python_test_library="benchmark-only"
        )
        fixture_recipe = {
            "id": "fixture",
            "profile": "chosen",
            "server_config_path": "profiles.json",
            "protocol_path": "limits.json",
            "runtime_freeze": "freeze.json",
            "server_config_sha256": put(
                self.project / "profiles.json",
                json_bytes({"chosen": {"model": "local", "sampling": {}}, "other": {}}),
            ),
            "protocol_sha256": put(self.project / "limits.json", json_bytes(protocol)),
            "runtime_freeze_sha256": put(
                self.project / "freeze.json", json_bytes(freeze)
            ),
        }
        put(
            self.project / "configs/delegate-recipes-v1.json",
            json_bytes({"recipes": [fixture_recipe]}),
        )
        put(self.repo / "bin/tool", b"starter")
        (self.repo / "bin/tool").chmod(0o750)
        put(self.repo / "guide.md", b"documentation")
        put(self.repo / "unselected", b"other material")
        self.checker = self.root / "expected.txt"
        put(self.checker, b"private expectation")
        self.spec = {
            "label": "Edit the tool",
            "brief": "Improve bin/tool.",
            "recipe_id": "fixture",
            "input_files": ["bin/tool", "guide.md"],
            "allowed_write_paths": ["bin/tool", "new.md"],
            "checks": [
                {"name": "outer check", "argv": ["/bin/python3", "-V"], "timeout": 3}
            ],
            "check_files": {"expected.txt": str(self.checker)},
            "task_seconds": 90,
            "verification_seconds": 15,
            "admission": {
                "mode": "outer_only_experimental",
                "approved": True,
                "reason": "test fixture",
            },
        }
        self.admit()

    def admit(self):
        with tempfile.TemporaryDirectory(dir=self.root) as directory:
            snapshot = create_snapshot(
                self.repo,
                self.spec["input_files"],
                self.spec["allowed_write_paths"],
                Path(directory) / "snapshot",
            )
        self.spec["admission"]["public_contract_sha256"] = packages.public_contract_id(
            snapshot["snapshot_id"],
            self.spec["brief"],
            public_conditions=self.spec.get("public_conditions"),
        )

    def register(self):
        return packages.register(
            self.spec, project=self.project, source_project=self.repo, store=self.store
        )

    def receiving_manifest(self):
        def git(*args):
            return subprocess.check_output(["git", "-C", self.repo, *args])

        git("init", "-q")
        git("add", ".")
        git(
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.invalid",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "-qm",
            "fixture",
        )
        self.spec["revision"] = git("rev-parse", "HEAD").decode().strip()
        if "expected.txt" in self.spec["check_files"]:
            self.spec["check_files"]["expected.txt"] = self.checker.name
        del self.spec["admission"]["public_contract_sha256"]
        manifest = self.root / "assignment.json"
        manifest.write_bytes(json_bytes(self.spec))
        return manifest

    def static_review_spec(self):
        self.spec.update(
            tool_profile="static-review-v1",
            brief="Assess the tool.",
            allowed_write_paths=["review.json"],
            checks=[],
            check_files={},
            public_conditions={
                "json-fields": {
                    "path": "review.json",
                    "fields": {"answer": {"max_chars": 200}},
                }
            },
        )

    def test_static_review_binds_profile_and_inputs_through_preparation(self):
        self.static_review_spec()
        citations = {"min_items": 1, "max_items": 2, "item_enum": ["Q", "I"]}
        self.spec["public_conditions"]["json-fields"]["fields"]["citations"] = citations
        manifest = self.receiving_manifest()
        out = self.root / "prepared"
        ids = prepare(manifest, self.repo, out)
        self.spec = json.loads((out / "spec.json").read_bytes())
        regular = packages.public_contract_id(
            ids["snapshot_id"],
            self.spec["brief"],
            public_conditions=self.spec["public_conditions"],
        )
        self.assertNotEqual(ids["public_contract_sha256"], regular)
        registration = self.register()
        package, record = packages.verify_package(
            registration["package_id"], self.store
        )
        runtime = package / "runtime"
        task = runtime / "tasks/delegated-task"
        brief = (task / "public/task.md").read_text()
        self.assertEqual(brief, (out / "task.md").read_text())
        self.assertIn(hashlib.sha256(b"starter").hexdigest(), brief)
        self.assertNotIn("run_checks", brief)
        limits = json.loads(
            (runtime / "configs/protocols/delegated-v1.json").read_bytes()
        )
        for config in (limits, record, json.loads((task / "task.json").read_bytes())):
            self.assertEqual(config["tool_profile"], "static-review-v1")
        self.assertNotIn("fresh_context", limits)
        self.assertFalse(limits["run_checks"])
        self.assertEqual(
            limits["review_fields"], {"answer": {"max_chars": 200}, "citations": citations}
        )
        self.assertIn('"item_enum":["Q","I"]', brief)
        for directory in ("public-conditions", "private/public-conditions"):
            frozen = packages.read(task / directory / "json_fields.json")
            self.assertEqual(frozen["fields"], limits["review_fields"])
        fields = self.spec["public_conditions"]["json-fields"]["fields"]
        with patch.dict(fields["citations"], item_enum=["Q", "R"]):
            with self.assertRaisesRegex(ValueError, "different public contract"):
                self.register()
        from harness_lab.runtime.protocol import (
            require_task_protocol,
            validate_protocol,
        )

        for change in (
            {"tool_profile": "unknown"},
            {"review_fields": None},
            {"run_checks": True},
            {"read_file": False},
            {"fresh_context": {"summary_checkpoint": True}},
        ):
            with (
                self.subTest(change=change),
                self.assertRaisesRegex(ValueError, "static review"),
            ):
                validate_protocol(limits | change)
        with self.assertRaisesRegex(ValueError, "profiles disagree"):
            require_task_protocol({"kind": "delegated-repository"}, limits)
        del self.spec["tool_profile"]
        with self.assertRaisesRegex(ValueError, "different public contract"):
            self.register()

    def test_static_review_fails_closed_on_conflicting_options(self):
        self.static_review_spec()
        for change in (
            {"tool_profile": "static"},
            {"tool_profile": None},
            {"checkpoint_progress": True},
            {"apprentice_notes": True},
            {"allowed_write_paths": ["review.json", "other"]},
            {"check_files": {"check.py": str(self.checker)}},
            {
                "checks": [
                    {"name": "extra", "argv": ["/bin/python3", "-V"], "timeout": 2}
                ]
            },
            {"public_conditions": {}},
            {
                "public_conditions": {
                    "memo-length": {"path": "review.json", "max_words": 1}
                }
            },
        ):
            with (
                self.subTest(change=change),
                self.assertRaisesRegex(ValueError, "Static review"),
            ):
                packages.validate_specification(self.spec | change)
        put(self.repo / "review.json", b"{}")
        self.spec["input_files"].append("review.json")
        with self.assertRaisesRegex(ValueError, "new review.json"):
            self.register()

    def test_receiving_cli_matches_library_and_registers_from_public_snapshot(self):
        self.spec["brief"] += "\n"
        self.spec["public_conditions"] = {
            "memo-length": {"path": "new.md", "max_words": 40}
        }
        manifest = self.receiving_manifest()
        out = self.root / "prepared"
        result = subprocess.check_output(
            [
                sys.executable,
                "-S",
                ROOT / "scripts/delegate_job.py",
                "prepare",
                manifest,
                "--source-project",
                self.repo,
                "--output",
                out,
            ],
            cwd=self.repo,
        )
        ids = json.loads(result)
        snapshot = create_snapshot(
            self.repo,
            ["bin/tool", "guide.md"],
            ["bin/tool", "new.md"],
            self.root / "reference-snapshot",
        )
        expected_id = packages.public_contract_id(
            snapshot["snapshot_id"],
            self.spec["brief"],
            public_conditions=self.spec["public_conditions"],
        )
        self.assertEqual(
            ids,
            {
                "revision": self.spec["revision"],
                "snapshot_id": snapshot["snapshot_id"],
                "public_contract_sha256": expected_id,
            },
        )
        spec = packages.read(out / "spec.json")
        self.assertEqual(spec["admission"]["public_contract_sha256"], expected_id)
        public = out / "source/public"
        registered = packages.register(
            spec, project=self.project, store=self.store, source_project=public
        )
        package, _ = packages.verify_package(registered["package_id"], self.store)
        task = package / "runtime/tasks/delegated-task"
        self.assertEqual(
            (out / "task.md").read_bytes(), (task / "public/task.md").read_bytes()
        )
        self.assertEqual(
            {
                p.relative_to(public).as_posix()
                for p in public.rglob("*")
                if p.is_file()
            },
            {"bin/tool", "guide.md"},
        )
        self.assertEqual(
            (task / "private/expected.txt").read_bytes(), self.checker.read_bytes()
        )
        self.spec["brief"] += "Report the result."
        manifest.write_bytes(json_bytes(self.spec))
        changed = prepare(manifest, self.repo, self.root / "second")
        self.assertEqual(changed["snapshot_id"], ids["snapshot_id"])
        self.assertNotEqual(changed["public_contract_sha256"], expected_id)
        with self.assertRaises(FileExistsError):
            prepare(manifest, self.repo, out)

    def test_blind_receipts_remain_private_and_resolve_from_manifest(self):
        manifest = self.receiving_manifest()
        admission = {"approved": True, "mode": "blind_reviewed"}
        for key in ("blind_review", "sealed_solution"):
            name = key + ".txt"
            admission[key] = {
                "path": name,
                "sha256": put(self.root / name, key.encode()),
            }
        self.spec["admission"] = admission
        manifest.write_bytes(json_bytes(self.spec))
        out = self.root / "blind"
        prepare(manifest, self.repo, out)
        spec = packages.read(out / "spec.json")
        for key in ("blind_review", "sealed_solution"):
            name = admission[key]["path"]
            self.assertEqual(spec["admission"][key]["path"], str(self.root / name))
            self.assertFalse((out / "source/public" / name).exists())
        (self.root / "sealed_solution.txt").write_text("changed")
        with self.assertRaisesRegex(ValueError, "changed blind admission evidence"):
            prepare(manifest, self.repo, self.root / "stale")

    def test_receiving_prepare_rejects_unbound_or_private_inputs(self):
        manifest = self.receiving_manifest()
        output = self.root / "prepared"

        def reject(message):
            manifest.write_bytes(json_bytes(self.spec))
            with self.assertRaisesRegex(ValueError, message):
                prepare(manifest, self.repo, output)
            self.assertFalse(output.exists())

        self.spec["input_files"].append("bin/__init__.py")
        manifest.write_bytes(json_bytes(self.spec))
        with self.assertRaisesRegex(FileNotFoundError, "bin/__init__"):
            prepare(manifest, self.repo, output)
        self.assertFalse(output.exists())
        self.spec["input_files"].pop()
        self.spec["admission"]["approved"] = False
        reject("explicit admission")
        self.spec["admission"]["approved"] = True
        self.spec["admission"]["public_contract_sha256"] = "0" * 64
        reject("different public contract")
        del self.spec["admission"]["public_contract_sha256"]
        self.spec["check_files"]["expected.txt"] = str(self.repo / "guide.md")
        reject("separate from public inputs")
        self.spec["check_files"] = {}
        (self.repo / "guide.md").write_text("uncommitted")
        reject("differs from the pinned revision")
        (self.repo / "guide.md").write_bytes(b"documentation")
        (self.repo / "bin/tool").chmod(0o644)
        reject("differs from the pinned revision")
        self.spec["revision"] = "0" * 40
        reject("requested revision")

    def test_private_before_publication_under_both_masks(self):
        packages_dir = self.store / "packages"
        packages_dir.mkdir(parents=True)
        packages_dir.chmod(0o755)
        ids = set()
        original = packages.verify_contents

        def inspect_pending(directory, identifier):
            self.assertTrue(directory.name.startswith(".preparing-"))
            self.assertEqual(directory.stat().st_mode & 0o777, 0o700)
            self.assertEqual((directory / "source/public/bin/tool").read_bytes(), b"starter")
            original(directory, identifier)

        for mask in (0, 0o077):
            previous = os.umask(mask)
            try:
                with patch.object(packages, "verify_contents", side_effect=inspect_pending):
                    result = self.register()
            finally:
                os.umask(previous)
            package = packages_dir / result["package_id"]
            ids.add(package.name)
            self.assertEqual(package.stat().st_mode & 0o777, 0o700)
            self.assertEqual((package / "source/public/bin/tool").stat().st_mode & 0o111, 0o110)
            shutil.rmtree(package)
        self.assertEqual(len(ids), 1)
        self.assertEqual(packages_dir.stat().st_mode & 0o777, 0o755)

    def test_failed_registration_keeps_pending_inputs_private(self):
        def fail(directory, identifier):
            self.assertEqual(directory.stat().st_mode & 0o777, 0o700)
            raise ValueError("synthetic failure")

        with patch.object(packages, "verify_contents", side_effect=fail):
            with self.assertRaisesRegex(ValueError, "synthetic failure"):
                self.register()
        self.assertEqual(list((self.store / "packages").iterdir()), [])

    def test_register_verify_and_reuse_exact_package(self):
        first = self.register()
        package, record = packages.verify_package(first["package_id"], self.store)
        task = package / "runtime/tasks/delegated-task"
        public = task / "public"
        self.assertEqual(
            {
                p.relative_to(public).as_posix()
                for p in public.rglob("*")
                if p.is_file()
            },
            {"task.md", "guide.md", "bin/tool"},
        )
        self.assertEqual((public / "bin/tool").read_bytes(), b"starter")
        self.assertEqual((public / "bin/tool").stat().st_mode & 0o111, 0o110)
        brief = (public / "task.md").read_text()
        for line in [
            self.spec["brief"],
            "- editable: bin/tool",
            "- editable: new.md",
            "- read-only: guide.md",
        ]:
            self.assertIn(line, brief.splitlines())
        self.assertEqual(
            (task / "private/expected.txt").read_bytes(), self.checker.read_bytes()
        )
        self.assertEqual(
            json.loads((task / "private/checks.json").read_bytes())["checks"],
            self.spec["checks"],
        )
        self.assertEqual(
            json.loads((package / "runtime/configs/servers.json").read_bytes()),
            {"chosen": {"model": "local", "sampling": {}}},
        )
        limits = json.loads(
            (package / "runtime/configs/protocols/delegated-v1.json").read_bytes()
        )
        self.assertEqual(
            [
                limits[k]
                for k in (
                    "task_wall_seconds",
                    "agent_wall_seconds",
                    "verification_reserve_seconds",
                    "request_timeout_seconds",
                )
            ],
            [90, 75, 15, 75],
        )
        self.assertNotIn("behavioral_gate", limits)
        self.assertNotIn("python_test_library", limits)
        self.assertEqual(record["snapshot_id"], first["snapshot_id"])
        self.assertEqual(self.register(), first)
        self.assertEqual(list(package.parent.iterdir()), [package])

        self.checker.write_bytes(b"revised expectation")
        second = self.register()
        self.assertEqual(first["snapshot_id"], second["snapshot_id"])
        self.assertNotEqual(first["package_id"], second["package_id"])
        packages.verify_package(first["package_id"], self.store)

    def test_public_condition_is_admitted_and_replayed_from_the_same_checker(self):
        rule = {"path": "new.md", "max_words": 399}
        self.spec["public_conditions"] = {"memo-length": rule}
        with self.assertRaisesRegex(ValueError, "different public contract"):
            self.register()
        self.admit()
        result = self.register()
        package, record = packages.verify_package(result["package_id"], self.store)
        task = package / "runtime/tasks/delegated-task"
        public = task / "public-conditions/memo_length.py"
        trusted = task / "private/public-conditions/memo_length.py"
        self.assertEqual(public.read_bytes(), trusted.read_bytes())
        self.assertEqual(
            record["public_conditions"],
            {
                "memo-length": {
                    **rule,
                    "checker_sha256": hashlib.sha256(public.read_bytes()).hexdigest(),
                }
            },
        )
        brief = (task / "public/task.md").read_text()
        snapshot = load_snapshot(package / "source")[0]
        self.assertEqual(
            brief,
            packages.task_text(
                self.spec["brief"],
                snapshot,
                public_conditions=self.spec["public_conditions"],
            ),
        )
        plan = packages.read(task / "private/checks.json")["checks"]
        self.assertEqual([c["name"] for c in plan], ["memo-length", "outer check"])
        self.assertIn(
            " ".join(plan[0]["argv"]).replace(
                "/evaluation/public-conditions/", "/conditions/"
            ),
            brief,
        )
        self.assertNotIn("outer check", brief)
        self.assertNotIn("expected.txt", brief)
        self.assertFalse((task / "public/memo_length.py").exists())
        self.assertEqual(plan[0]["argv"][4:], ["/workspace/new.md", "399"])
        for content, expected, passes in [
            ("word\u2003" * 399, "399 words, maximum 399", True),
            ("word\t" * 400, "400 words, maximum 399, cut at least 1", False),
            ("", "0 words", True),
            (b"\xff", "FAIL memo-length", False),
            (None, "No such file", False),
        ]:
            memo = self.root / "delivery"
            if content is None:
                memo.unlink()
            else:
                memo.write_bytes(
                    content if isinstance(content, bytes) else content.encode()
                )
            # Only these trusted checker bytes execute; the memo is input data.
            for checker in (public, trusted):
                with self.subTest(checker=checker, expected=expected):
                    check = subprocess.run(
                        [sys.executable, "-I", "-S", checker, memo, "399"],
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(check.returncode, 0 if passes else 1)
                    self.assertIn(expected, check.stdout)
        for key, value in (("max_words", 400), ("path", "bin/tool")):
            with (
                patch.dict(rule, {key: value}),
                self.assertRaisesRegex(ValueError, "different public contract"),
            ):
                self.register()
        trusted.write_text("# changed")
        with self.assertRaisesRegex(ValueError, "integrity"):
            packages.verify_package(result["package_id"], self.store)

    def test_json_condition_combines_with_memo_and_stays_out_of_public_inputs(self):
        fields = {"choice": {"enum": ["a", "b"]}}
        rule = {"path": "new.md", "fields": fields}
        self.spec["public_conditions"] = {
            "json-fields": rule,
            "memo-length": {"path": "bin/tool", "max_words": 5},
        }
        self.admit()
        result = self.register()
        package, record = packages.verify_package(result["package_id"], self.store)
        task = package / "runtime/tasks/delegated-task"
        public = task / "public-conditions"
        trusted = task / "private/public-conditions"
        self.assertEqual(
            {p.name for p in public.iterdir()},
            {"memo_length.py", "json_fields.py", "json_fields.json"},
        )
        for path in public.iterdir():
            self.assertEqual(path.read_bytes(), (trusted / path.name).read_bytes())
            self.assertFalse((task / "public" / path.name).exists())
        self.assertEqual(packages.read(public / "json_fields.json"), rule)
        self.assertEqual(
            record["public_conditions"]["json-fields"],
            {
                **rule,
                "checker_sha256": hashlib.sha256(
                    (public / "json_fields.py").read_bytes()
                ).hexdigest(),
            },
        )
        plan = packages.read(task / "private/checks.json")["checks"]
        self.assertEqual(
            [c["name"] for c in plan], ["memo-length", "json-fields", "outer check"]
        )
        self.assertEqual(
            plan[1]["argv"][-1], "/evaluation/public-conditions/json_fields.py"
        )
        brief = (task / "public/task.md").read_text()
        self.assertIn("/bin/python3 -I -S /conditions/json_fields.py", brief)
        self.assertEqual(brief.count("## Public acceptance conditions"), 1)
        self.assertNotIn("outer check", brief)
        self.assertNotIn("expected.txt", brief)
        with patch.dict(fields, choice={"enum": ["b"]}):
            with self.assertRaisesRegex(ValueError, "different public contract"):
                self.register()
        with patch.dict(rule, path="guide.md"):
            with self.assertRaisesRegex(ValueError, "allowed write path"):
                self.register()
        with patch.dict(self.spec["checks"][0], name="json-fields"):
            with self.assertRaisesRegex(ValueError, "duplicate check"):
                self.register()
        (public / "json_fields.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "integrity"):
            packages.verify_package(result["package_id"], self.store)

    def test_rejects_invalid_public_conditions_and_duplicate_check_names(self):
        for value in [
            None,
            [],
            {"other": {}},
            {"memo-length": {"path": "new.md"}},
            {"memo-length": {"path": "../secret", "max_words": 1}},
            {"memo-length": {"path": "guide.md", "max_words": 1}},
            {"memo-length": {"path": "new.md", "max_words": -1}},
            {"memo-length": {"path": "new.md", "max_words": True}},
        ]:
            with (
                self.subTest(value=value),
                patch.dict(self.spec, public_conditions=value),
            ):
                with self.assertRaises(ValueError):
                    self.register()
        self.spec["public_conditions"] = {
            "memo-length": {"path": "new.md", "max_words": 0}
        }
        self.spec["checks"][0]["name"] = "memo-length"
        with self.assertRaisesRegex(ValueError, "duplicate check name"):
            self.register()

    def test_retired_task_selector_cannot_choose_a_recipe(self):
        del self.spec["recipe_id"]
        self.spec["recipe_task"] = "example"
        with self.assertRaisesRegex(ValueError, "retired.*recipe_id"):
            self.register()

    def test_blind_admission_with_writable_notebook(self):
        self.spec.update(apprentice_notes=True, checkpoint_progress=True)
        put(self.repo / "SUBAGENTS.md", b"working notes")
        self.spec["input_files"].append("SUBAGENTS.md")
        self.spec["allowed_write_paths"].append("SUBAGENTS.md")
        self.spec["admission"] = {"approved": True}
        for field in ("blind_review", "sealed_solution"):
            path = self.root / field
            self.spec["admission"][field] = {
                "path": str(path),
                "sha256": put(path, field.encode()),
            }
        self.admit()
        registration = self.register()
        package, record = packages.verify_package(
            registration["package_id"], self.store
        )
        self.assertEqual(
            record["apprentice_notes"],
            {
                "enabled": True,
                "path": "SUBAGENTS.md",
                "sha256": hashlib.sha256(b"working notes").hexdigest(),
                "editable": True,
            },
        )
        task = package / "runtime/tasks/delegated-task"
        self.assertEqual((task / "public/SUBAGENTS.md").read_bytes(), b"working notes")
        self.assertIn("Read SUBAGENTS.md", (task / "public/task.md").read_text())
        self.assertEqual(
            json.loads((task / "task.json").read_bytes())["admission_mode"],
            "blind_reviewed",
        )
        self.assertTrue(
            json.loads(
                (package / "runtime/configs/protocols/delegated-v1.json").read_bytes()
            )["checkpoint_progress"]
        )
        (self.root / "sealed_solution").write_text("changed")
        with self.assertRaisesRegex(ValueError, "admission evidence"):
            self.register()

    def test_changed_contract_is_rejected_before_publication(self):
        for field, value in [
            ("brief", "Another assignment"),
            ("allowed_write_paths", ["bin/tool"]),
        ]:
            with self.subTest(field), patch.dict(self.spec, {field: value}):
                with self.assertRaisesRegex(ValueError, "different public contract"):
                    self.register()
        (self.repo / "guide.md").write_text("new input")
        with self.assertRaisesRegex(ValueError, "different public contract"):
            self.register()
        self.assertEqual(list((self.store / "packages").iterdir()), [])

    def test_changed_recipe_inputs_are_rejected(self):
        for name in ("profiles.json", "limits.json", "freeze.json"):
            path = self.project / name
            original = path.read_bytes()
            with self.subTest(name):
                path.write_bytes(original + b"\n")
                with self.assertRaisesRegex(ValueError, "Recipe .*changed"):
                    self.register()
            path.write_bytes(original)
        self.assertFalse((self.store / "packages").exists())

    def test_profile_is_pinned_even_if_checkout_changes_during_preparation(self):
        def snapshot_while_profile_changes(*args, **kwargs):
            snapshot = create_snapshot(*args, **kwargs)
            put(
                self.project / "profiles.json",
                json_bytes({"chosen": {"model": "next"}}),
            )
            return snapshot

        with patch.object(packages, "create_snapshot", snapshot_while_profile_changes):
            first = self.register()
        package, _ = packages.verify_package(first["package_id"], self.store)
        profile = json.loads((package / "runtime/configs/servers.json").read_bytes())
        self.assertEqual(profile["chosen"]["model"], "local")
        with self.assertRaisesRegex(ValueError, "Recipe .*changed"):
            self.register()

    def test_registration_rechecks_an_existing_package(self):
        first = self.register()
        package = self.store / "packages" / first["package_id"]
        changed = package / "runtime/tasks/delegated-task/private/expected.txt"
        changed.write_bytes(b"altered")
        with self.assertRaisesRegex(ValueError, "file integrity"):
            self.register()
        self.assertEqual(changed.read_bytes(), b"altered")
        self.assertEqual(list(package.parent.iterdir()), [package])

    def test_rejects_unadmitted_or_unverifiable_assignments(self):
        cases = [
            ({"recipe_task": "example"}, "retired"),
            ({"recipe_id": "unregistered"}, "registered recipe"),
            ({"verification_seconds": 46}, "verification reserve"),
            ({"admission": {"approved": False}}, "admission required"),
            ({"check_files": {"checks.json": str(self.checker)}}, "check filename"),
            ({"apprentice_notes": True}, "explicit input"),
        ]
        for override, reason in cases:
            with self.subTest(override=override), patch.dict(self.spec, override):
                with self.assertRaisesRegex(ValueError, reason):
                    self.register()
        self.assertEqual(list((self.store / "packages").glob("*")), [])

    def test_retired_runtime_requires_original_installation(self):
        first = self.register()
        (self.project / ".venv/bin/python").unlink()
        with self.assertRaisesRegex(ValueError, "Registered runtime unavailable.*original"):
            packages.verify_package(first["package_id"], self.store)

    def test_rejects_changed_registration_metadata_and_environment_target(self):
        first = self.register()
        package = self.store / "packages" / first["package_id"]
        metadata = package / "package.json"
        original = metadata.read_bytes()
        changed = json.loads(original)
        changed["label"] = "another assignment"
        metadata.write_bytes(json_bytes(changed))
        with self.assertRaisesRegex(ValueError, "identity mismatch"):
            packages.verify_package(first["package_id"], self.store)
        metadata.write_bytes(original)

        replacement = self.root / "other-env"
        put(replacement / "bin/python", b"inert launcher")
        link = package / "runtime/.venv"
        link.unlink()
        link.symlink_to(replacement)
        with self.assertRaisesRegex(ValueError, "environment link"):
            packages.verify_package(first["package_id"], self.store)

    def test_task_copies_preserve_admitted_execute_permissions(self):
        first = self.register()
        task = (
            self.store
            / "packages"
            / first["package_id"]
            / "runtime/tasks/delegated-task"
        )
        for parent in [task / "public", task / "private/snapshot/public"]:
            with self.subTest(copy=parent.relative_to(task)):
                tool = parent / "bin/tool"
                original_mode = tool.stat().st_mode
                tool.chmod(0o700)
                try:
                    with self.assertRaisesRegex(ValueError, "permission"):
                        packages.verify_package(first["package_id"], self.store)
                finally:
                    tool.chmod(original_mode)
        packages.verify_package(first["package_id"], self.store)

    def test_concurrent_identical_registrations_return_one_package(self):
        barrier = Barrier(2, timeout=10)
        rename = Path.rename

        def publish_together(source, destination):
            barrier.wait()
            return rename(source, destination)

        with (
            patch.object(Path, "rename", publish_together),
            ThreadPoolExecutor(max_workers=2) as pool,
        ):
            jobs = [pool.submit(self.register) for _ in range(2)]
            first, second = [job.result() for job in jobs]
        self.assertEqual(first, second)
        package, _ = packages.verify_package(first["package_id"], self.store)
        self.assertEqual(list(package.parent.iterdir()), [package])

    def install_current_runtime(self):
        for script in (ROOT / "scripts").glob("*.py"):
            shutil.copyfile(script, self.project / "scripts" / script.name)
        source_package = self.project / "harness_lab"
        manifest = ROOT / "harness_lab/runtime-files.txt"
        for name in (
            "runtime-files.txt", "delegated-entrypoints.txt", "delegated-modules.txt",
            *manifest.read_text().splitlines(),
        ):
            put(source_package / name, (ROOT / "harness_lab" / name).read_bytes())

    def test_delegated_entrypoints_bind_only_selected_scripts(self):
        self.install_current_runtime()
        first = self.register()
        package, _ = packages.verify_package(first["package_id"], self.store)
        runtime = package / "runtime"
        selection = (ROOT / "harness_lab/delegated-entrypoints.txt").read_text().splitlines()
        self.assertEqual({p.name for p in (runtime / "scripts").iterdir()}, set(selection))
        self.assertNotIn("check_docs_spacing.py", selection)
        for filename, expected_same in (("check_docs_spacing.py", True), ("run_trial.py", False)):
            with self.subTest(filename=filename):
                with (self.project / "scripts" / filename).open("a") as stream:
                    stream.write("\n# packaging control\n")
                current = self.register()
                self.assertEqual(current["snapshot_id"], first["snapshot_id"])
                self.assertEqual(current["package_id"] == first["package_id"], expected_same)
        packages.verify_package(first["package_id"], self.store)
        for profile, wrapper in (("skaia", "with_background_released.py"),
                                 ("dedicated", "with_dedicated_gpu.py")):
            with self.subTest(profile=profile):
                root = self.root / "lab"
                result = subprocess.run(
                    [sys.executable, "-EBS", runtime / "scripts/launch_pilot.py",
                     "--tasks", packages.TASK, "--protocol", "delegated-v1", "--profile", "chosen",
                     "--output", root / "runs/control", "--dry-run"],
                    cwd=self.root, capture_output=True, text=True, timeout=10,
                    env=os.environ | {"LOCAL_HARNESS_HOST_PROFILE": profile,
                                      "LOCAL_HARNESS_ROOT": str(root)},
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                launchers = [Path(arg) for arg in json.loads(result.stdout) if arg.endswith(".py")]
                captured = root / "runs/control/inputs/scripts"
                self.assertIn(captured / "serve_trial.py", launchers)
                self.assertIn(captured / wrapper, launchers)
                for path in launchers:
                    self.assertEqual(path.parent, captured)
                    self.assertTrue((runtime / "scripts" / path.name).is_file(), path)

    def test_delegated_entrypoint_must_be_present_and_regular(self):
        self.install_current_runtime()
        script = self.project / "scripts/run_trial.py"
        script.unlink()
        with self.assertRaisesRegex(ValueError, "regular package source"):
            self.register()
        script.symlink_to(ROOT / "scripts/run_trial.py")
        with self.assertRaisesRegex(ValueError, "regular package source"):
            self.register()
        self.assertEqual(list((self.store / "packages").iterdir()), [])

    def test_only_shipped_modules_bind_the_package_and_its_receipt(self):
        self.install_current_runtime()
        # Only cache directories inside a package may be ignored.
        self.store = self.root / "__pycache__" / "store"
        source = self.project / "harness_lab"
        first = self.register()
        package, record = packages.verify_package(first["package_id"], self.store)
        inventory = (source / "delegated-modules.txt").read_text().splitlines()
        prefix = "runtime/harness_lab/"
        self.assertEqual(
            {
                name.removeprefix(prefix)
                for name in record["files"]
                if name.startswith(prefix)
            },
            {"runtime-files.txt", *inventory},
        )
        for name in (
            "observatory/server.py",
            "delegation/apply.py",
            "runtime/reference_model.py",
        ):
            with self.subTest(unrelated=name):
                with (source / name).open("a") as stream:
                    stream.write("\n# operator edit\n")
                self.assertEqual(self.register(), first)
        required = "runtime/coding_agent.py"
        with (source / required).open("a") as stream:
            stream.write("\n# Worker edit\n")
        second = self.register()
        self.assertEqual(first["snapshot_id"], second["snapshot_id"])
        self.assertNotEqual(first["package_id"], second["package_id"])
        packages.verify_package(first["package_id"], self.store)
        (package / prefix / required).write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError, "integrity mismatch"):
            packages.verify_package(first["package_id"], self.store)

    def test_module_selection_cannot_fall_back_in_the_operator_checkout(self):
        self.install_current_runtime()
        selection = self.project / "harness_lab/delegated-modules.txt"
        with patch("harness_lab.runtime.sources.PROJECT", self.project):
            selection.unlink()
            with self.assertRaisesRegex(ValueError, "delegated-modules.txt"):
                self.register()
            selection.symlink_to(ROOT / "harness_lab/delegated-modules.txt")
            with self.assertRaisesRegex(ValueError, "regular package source"):
                self.register()
        self.assertEqual(list((self.store / "packages").iterdir()), [])

    def test_delegated_inventory_rejects_graders_and_unreceipted_paths(self):
        self.install_current_runtime()
        selection = self.project / "harness_lab/delegated-modules.txt"
        for extra, message in (
            ("task_graders/__init__.py", "ladder graders"),
            ("__pycache__/__init__.py", "Invalid Python module path"),
        ):
            with self.subTest(extra=extra):
                selection.write_text(f"__init__.py\n{extra}\n")
                with self.assertRaisesRegex(ValueError, message):
                    self.register()
        self.assertEqual(list((self.store / "packages").iterdir()), [])

    def test_pre_selection_receipt_keeps_its_original_inventory(self):
        self.install_current_runtime()
        source = self.project / "harness_lab"
        selection = source / "delegated-modules.txt"
        selection.unlink()
        old = self.register()
        selection.write_bytes((ROOT / "harness_lab/delegated-modules.txt").read_bytes())
        new = self.register()
        self.assertEqual(old["snapshot_id"], new["snapshot_id"])
        self.assertNotEqual(old["package_id"], new["package_id"])
        path = "runtime/harness_lab/observatory/server.py"
        root, record = packages.verify_package(old["package_id"], self.store)
        self.assertIn(path, record["files"])
        self.assertNotIn(
            path, packages.verify_package(new["package_id"], self.store)[1]["files"]
        )
        (root / path).unlink()
        with self.assertRaisesRegex(ValueError, "integrity mismatch"):
            packages.verify_package(old["package_id"], self.store)

    def test_invalid_entrypoint_list_refuses_registration(self):
        self.install_current_runtime()
        selection = self.project / "harness_lab/delegated-entrypoints.txt"
        for data in ("", "run_trial.py\nrun_trial.py\n", "../setup.py\n"):
            with self.subTest(data=data):
                selection.write_text(data)
                with self.assertRaisesRegex(ValueError, "unique top-level Python filenames"):
                    self.register()
        selection.unlink()
        with patch.object(packages, "PROJECT", self.project):
            with self.assertRaisesRegex(ValueError, "delegated-entrypoints.txt"):
                self.register()
        self.assertEqual(list((self.store / "packages").iterdir()), [])

    def test_frozen_runtime_exports_diff_without_checkout(self):
        self.install_current_runtime()
        source_package = self.project / "harness_lab"
        selected = (source_package / "delegated-modules.txt").read_text()
        runtime_files = {"runtime-files.txt", *selected.splitlines()}
        put(source_package / "observatory/unlisted.py", b"")
        put(source_package / "notes.txt", b"unrelated")
        put(source_package / "__pycache__/bounded_diff.pyc", b"stale")
        registration = self.register()
        package, _ = packages.verify_package(registration["package_id"], self.store)
        runtime = package / "runtime"
        help_result = subprocess.run(
            [sys.executable, "-EBS", runtime / "scripts/delegate_job.py", "wait", "--help"],
            cwd=self.root, capture_output=True, text=True, check=True, timeout=10,
        )
        self.assertIn("--timeout", help_result.stdout)
        for args in (
            ["register", "unused"],
            ["prepare", "unused", "--source-project", ".", "--output", "unused"],
        ):
            result = subprocess.run(
                [sys.executable, "-EBS", runtime / "scripts/delegate_job.py", *args],
                cwd=self.root, capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn("full operator checkout", result.stderr)
        self.assertEqual(
            {
                p.relative_to(runtime / "harness_lab").as_posix()
                for p in (runtime / "harness_lab").rglob("*") if p.is_file()
            },
            runtime_files,
        )
        copied_manifest = (runtime / "harness_lab/runtime-files.txt").read_text()
        self.assertEqual(copied_manifest, selected)
        self.assertNotIn("task_graders/", copied_manifest)
        grader = source_package / "task_graders/tabreport.py"
        grader.write_text("# Changed ladder implementation\n")
        self.assertEqual(self.register()["package_id"], registration["package_id"])
        from harness_lab.runtime.sources import copy_package
        for name, source in (("campaign", runtime), ("ladder", self.project)):
            dest = self.root / name
            dest.mkdir()
            copy_package(source, dest)
            for module in ("task_graders/tabreport.py", "observatory/server.py"):
                self.assertEqual((dest / "harness_lab" / module).exists(), name == "ladder")
            if name == "campaign":
                self.assertEqual((dest / "harness_lab/runtime-files.txt").read_text(), selected)
        # Both launch styles must resolve to the files in this frozen runtime.
        probe = """\
import sys
from pathlib import Path

original = sys.path.copy()
from harness_lab import bounded_diff
from importlib.util import find_spec
from harness_lab.delegation import job, receipt
from harness_lab.progress import report, values
from harness_lab.evidence import citations, contract
from harness_lab.runtime import trial
from harness_lab.verification import delegated
import harness_lab

assert list(harness_lab.__path__) == [sys.argv[1]]
for module in (bounded_diff, job, receipt, report, values, citations, contract, trial, delegated):
    assert Path(module.__file__).is_relative_to(sys.argv[1])
for omitted in ("observatory", "delegation.package", "verification.git", "task_graders"):
    assert find_spec("harness_lab." + omitted) is None
assert job.verify_package is receipt.verify_package
assert sys.path == original
"""
        for cwd in (runtime, runtime / "scripts"):
            with self.subTest(cwd=cwd):
                subprocess.run(
                    [sys.executable, "-EBS", "-c", probe, str(runtime / "harness_lab")],
                    cwd=cwd, check=True, timeout=10,
                )

        snapshot = package / "source"
        workspace = self.root / "workspace"
        shutil.copytree(snapshot / "public", workspace)
        (workspace / "bin/tool").write_bytes(b"replacement\n")

        def export(runtime_root, destination):
            # The child sees the same import root as a script launched by filename.
            return subprocess.run(
                [
                    sys.executable, "-EBS", "-c",
                    "import sys; from harness_lab.delegation.artifacts import export_candidate; "
                    "export_candidate(*sys.argv[1:])",
                    str(snapshot), str(workspace), str(destination),
                ],
                cwd=runtime_root / "scripts",
                capture_output=True, text=True, timeout=10,
            )

        destination = self.root / "export"
        result = export(runtime, destination)
        self.assertEqual(result.returncode, 0, result.stderr)
        patch_lines = (destination / "changes.diff").read_text().splitlines()
        self.assertIn("-starter", patch_lines)
        self.assertIn("+replacement", patch_lines)

        broken = self.root / "broken-runtime"
        shutil.copytree(runtime, broken, symlinks=True)
        (broken / "harness_lab/bounded_diff.py").unlink()
        result = export(broken, self.root / "broken-export")
        self.assertNotEqual(result.returncode, 0)
        self.assertRegex(result.stderr, "ModuleNotFoundError|ImportError")
        self.assertIn("bounded_diff", result.stderr)
        packages.verify_package(registration["package_id"], self.store)

    def test_registration_requires_the_modern_package_and_regular_sources(self):
        source = self.project / "harness_lab"
        real = self.root / "package-source"
        put(real / "runtime-files.txt", b"__init__.py\nbounded_diff.py\n")
        put(real / "__init__.py", b"")
        put(real / "bounded_diff.py", b"# regular source")

        for marker in ("scripts/runtime_sources.py", "scripts/harness_lab.py"):
            with self.subTest(marker=marker):
                put(self.project / marker, b"# packaged layout")
                with self.assertRaisesRegex(ValueError, "Missing package directory"):
                    self.register()
                (self.project / marker).unlink()
        source.symlink_to(real, target_is_directory=True)
        with self.assertRaises(ValueError):
            self.register()
        source.unlink()
        shutil.copytree(real, source)
        for name in ("runtime-files.txt", "__init__.py", "bounded_diff.py"):
            with self.subTest(member=name):
                member = source / name
                member.unlink()
                with self.assertRaises(ValueError):
                    self.register()
                member.symlink_to(real / name)
                with self.assertRaises(ValueError):
                    self.register()
                member.unlink()
                shutil.copyfile(real / name, member)
        self.assertEqual(list((self.store / "packages").iterdir()), [])

    def test_registration_rejects_invalid_runtime_file_lists(self):
        source = self.project / "harness_lab"
        put(source / "__init__.py", b"")
        for names in (
            "", "__init__.py\n__init__.py", "__init__.py\nnotes.txt",
            "__init__.py\n../outside.py", "__init__.py\narea/module.py",
            "__init__.py\n/absolute.py", "__init__.py\narea//module.py",
        ):
            with self.subTest(names=names):
                put(source / "runtime-files.txt", names.encode())
                with self.assertRaises(ValueError):
                    self.register()

    def test_registration_rejects_symlinked_subpackage(self):
        source = self.project / "harness_lab"
        put(source / "runtime-files.txt", b"__init__.py\narea/__init__.py\n")
        put(source / "__init__.py", b"")
        outside = self.root / "area"
        put(outside / "__init__.py", b"")
        (source / "area").symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "regular package"):
            self.register()

    def test_registration_of_the_pre_manifest_pilot_layout(self):
        put(self.project / "scripts/bounded_diff.py", b"# pilot alias")
        source = self.project / "harness_lab"
        for name in ("__init__.py", "bounded_diff.py", "extra.py"):
            put(source / name, b"# pilot source")
        registration = self.register()
        package, _ = packages.verify_package(registration["package_id"], self.store)
        self.assertEqual(
            {p.name for p in (package / "runtime/harness_lab").iterdir()},
            {"__init__.py", "bounded_diff.py"},
        )
