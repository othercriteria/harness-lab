"""Check the public bindings documented in SNAPSHOT.md from a full clone."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REVIEW = ROOT / "examples/reviewing-worker-output"
PREPARE = ROOT / "examples/preparing-worker-package"
PUBLIC_SNAPSHOT = "c7b7b842d9cf7f32b4ca0b89aba04de5ee5e6421"
POLICY_FILES = ("scripts/checkpoint_policy.py", "tests/test_checkpoint_policy.py")
STARTER_FILES = ("observatory/app.js", "tests/test_observe_ui.js")


def blob(revision, name):
    return subprocess.check_output(
        ["git", "cat-file", "blob", f"{revision}:{name}"], cwd=ROOT
    )


def recipe_bytes(root, row, path_key, digest_key):
    name = row[path_key]
    path = (root / name).resolve()
    if Path(name).is_absolute() or not path.is_relative_to(root):
        raise ValueError(
            f"{path_key} must refer to a file in the public checkout: {name}"
        )
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != row[digest_key]:
        raise ValueError(f"SHA-256 mismatch for {path_key}: {name}")
    return data


def selection_binding(evidence, run):
    if "cohorts" in evidence:
        return next(cohort for cohort in evidence["cohorts"] if cohort["run"] == run)

    episode, attempt = next(
        (episode, attempt)
        for episode in evidence["episodes"]
        for attempt in episode["attempts"]
        if attempt["run"] == run and attempt["passed"]
    )
    task = attempt["task"]
    design = evidence["design"]["tasks"][task]
    arm = episode["name"]
    protocol = design.get("protocol_by_arm", {}).get(
        arm, {"name": design["protocol"], "sha256": design["protocol_sha256"]}
    )
    return {
        "task": task,
        "profile": episode["profile"],
        "protocol": protocol["name"],
        "protocol_sha256": protocol["sha256"],
        "prefix_request_sha256": design["warm"][arm]["sha256"],
    }


class PublicPinTests(unittest.TestCase):
    def test_sparse_receiver_can_replay_and_prepare_offline(self):
        with tempfile.TemporaryDirectory() as tmp:
            scratch = Path(tmp)
            clone = scratch / "reader"
            subprocess.run(
                ["git", "clone", "-q", "--shared", "--no-checkout", ROOT, clone],
                check=True,
            )
            revision = subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=ROOT
            ).strip()
            selection = blob(revision.decode(), "docs/receiver-checkout.paths")
            subprocess.run(
                ["git", "sparse-checkout", "set", "--no-cone", "--stdin"],
                cwd=clone,
                input=selection,
                check=True,
            )
            subprocess.run(
                ["git", "checkout", "-q", "--detach", revision], cwd=clone, check=True
            )
            materialized = subprocess.check_output(["git", "ls-files", "-t"], cwd=clone)
            self.assertEqual(
                {line[2:] for line in materialized.splitlines() if line.startswith(b"H ")},
                {line.removeprefix(b"/") for line in selection.splitlines()},
            )
            for name in (
                "configs",
                "tasks",
                "harness_lab/runtime",
                "harness_lab/task_graders",
                "harness_lab/delegation/job.py",
                "harness_lab/delegation/package.py",
            ):
                self.assertFalse((clone / name).exists(), name)
            self.assertEqual(
                list((clone / "results").iterdir()),
                [clone / "results/worker-trial-label-effort-001.json"],
            )
            env = {
                **os.environ,
                "LOCAL_HARNESS_ROOT": "deliberately-invalid",
                "BIG_MODELS_ROOT": "unusable",
                "PYTHONPATH": "",
            }
            python = [sys.executable, "-EBS"]
            replay = subprocess.check_output(
                [*python, "examples/replaying-worker-trace/replay.py"],
                cwd=clone,
                env=env,
            )
            self.assertIn(b"Maintainer decision: rejected", replay)

            # The receiver can itself be a sparse repository. Its pin and public
            # bytes are identical for the full and narrow preparation commands.
            name = "docs/receiver-checkout.md"
            manifest = json.loads(
                (
                    clone / "examples/checking-unbound-wrapper/assignment.json"
                ).read_bytes()
            )
            manifest.update(
                revision=revision.decode(),
                input_files=[name],
                allowed_write_paths=[name],
                brief="Review the receiver guide.",
            )
            manifest_path = scratch / "manifest.json"

            def compare_preparation(label):
                manifest_path.write_text(json.dumps(manifest))
                products = []
                for lab, dest in ((ROOT, scratch / (label + "-full")), (clone, scratch / (label + "-sparse"))):
                    stdout = subprocess.check_output(
                        [
                            *python,
                            lab / "scripts/delegate_job.py",
                            "prepare",
                            manifest_path,
                            "--source-project",
                            clone,
                            "--output",
                            dest,
                        ],
                        env=env,
                        cwd=scratch,
                    )
                    products.append(
                        (
                            json.loads(stdout),
                            *(
                                (dest / p).read_bytes()
                                for p in (
                                    "source/snapshot.json",
                                    "source/public/" + name,
                                    "spec.json",
                                    "task.md",
                                )
                            ),
                        )
                    )
                self.assertEqual(*products)

            compare_preparation("ordinary")
            manifest.update(
                tool_profile="static-review-v1",
                allowed_write_paths=["review.json"],
                public_conditions={
                    "json-fields": {
                        "path": "review.json",
                        "fields": {
                            "advice": {"max_chars": 500},
                            "topics": {
                                "min_items": 0,
                                "max_items": 2,
                                "item_enum": ["checkout", "preparation"],
                            },
                        },
                    }
                },
            )
            compare_preparation("static")
            operator = subprocess.run(
                [*python, "scripts/delegate_job.py", "status", "unused"],
                cwd=clone,
                env=env,
                capture_output=True,
            )
            self.assertNotEqual(operator.returncode, 0)
            self.assertIn(b"git sparse-checkout disable", operator.stderr)

    def test_release_channel_harbor_build_context_contains_only_public_inputs(self):
        source = ROOT / "tasks/release-channel"
        with tempfile.TemporaryDirectory() as tmp:
            task = Path(tmp) / "release-channel"
            subprocess.run(
                [
                    sys.executable,
                    "-S",
                    ROOT / "examples/harbor-release-channel/stage.py",
                    task,
                ],
                check=True,
            )
            build = task / "environment"
            public = (
                "public/task.md",
                "public/current-release.cjs",
                "public/tests/public.cjs",
            )
            self.assertEqual(
                {
                    p.relative_to(build).as_posix()
                    for p in build.rglob("*")
                    if p.is_file()
                },
                {"Dockerfile", "docker-compose.yaml", *public},
            )
            for name in public:
                self.assertEqual(
                    (build / name).read_bytes(), (source / name).read_bytes()
                )
                self.assertEqual(
                    (task / "tests" / name).read_bytes(), (source / name).read_bytes()
                )
            self.assertEqual(
                (task / "instruction.md").read_bytes(),
                (source / public[0]).read_bytes(),
            )

    def test_walkthrough_files_match_their_public_source_revisions(self):
        for directory, revision, files in (
            (
                REVIEW / "historical",
                "af8a47a87b0d122066bde0e3bc73a57c089f008b",
                POLICY_FILES,
            ),
            (
                PREPARE / "starter",
                "6a18691d6be8e5a35219e4ea1d0b94782b2f7c3d",
                STARTER_FILES,
            ),
        ):
            for name in files:
                with self.subTest(revision=revision, file=name):
                    self.assertTrue(
                        (directory / name).read_bytes() == blob(revision, name),
                        f"{directory.relative_to(ROOT)}/{name} differs from {revision}:{name}",
                    )

    def test_bundled_patches_reproduce_the_public_landings(self):
        for patch, starter, landing, files in (
            (
                REVIEW / "accepted/worker.patch",
                None,
                "1410543b7ca025d219d6d9400272a64d9ca01d0f",
                POLICY_FILES,
            ),
            (
                PREPARE / "landed.patch",
                PREPARE / "starter",
                "1aeaefed8ec5364b71bf276a8f74071ae355d41e",
                STARTER_FILES,
            ),
        ):
            with self.subTest(patch=patch.name), tempfile.TemporaryDirectory() as tmp:
                tree = Path(tmp)
                if starter:
                    shutil.copytree(starter, tree, dirs_exist_ok=True)
                subprocess.run(
                    ["git", "apply", "--no-index", str(patch)], cwd=tree, check=True
                )
                self.assertEqual(
                    {
                        p.relative_to(tree).as_posix()
                        for p in tree.rglob("*")
                        if p.is_file()
                    },
                    set(files),
                )
                for name in files:
                    self.assertTrue(
                        (tree / name).read_bytes() == blob(landing, name),
                        f"{patch.name} produced different bytes for {landing}:{name}",
                    )

    def test_walkthrough_runs_all_original_checkpoint_tests(self):
        run = subprocess.run(
            [
                sys.executable,
                "-B",
                "-S",
                "-m",
                "unittest",
                "discover",
                "-s",
                "tests",
                "-p",
                "test_checkpoint_policy.py",
            ],
            cwd=REVIEW / "historical",
            capture_output=True,
            text=True,
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertRegex(run.stderr, r"Ran 14 tests in [^\n]+\s+OK\s*$")

    def test_working_ladder_binds_the_selected_clocks_and_public_warmups(self):
        from harness_lab.inference.prefix_warmup import initial_request
        from harness_lab.runtime.protocol import load_protocol, require_task_protocol

        registry = json.loads((ROOT / "configs/ladder-recipes-v2.json").read_bytes())
        ladder = registry["tasks"]
        historical = json.loads(
            (ROOT / "configs/frontier-practical-recipes-v1.json").read_bytes()
        )
        self.assertEqual(
            set(ladder),
            {r["task"] for r in historical["recipes"]}
            | {
                "release-channel",
                "reservation-proof",
                "reservation-batch",
                "reservation-loop",
                "status-board-text",
                "status-board-visual",
                "switchyard-text",
                "switchyard-visual",
            },
        )
        profiles = json.loads((ROOT / "configs/servers.json").read_bytes())
        for task, row in ladder.items():
            with self.subTest(task=task):
                protocol = load_protocol(row["protocol"], ROOT)
                metadata = json.loads(
                    (ROOT / "tasks" / task / "task.json").read_bytes()
                )
                require_task_protocol(metadata, protocol)
                self.assertEqual(protocol["task_wall_seconds"], row["ceiling_seconds"])
                if row["selection_run"]:
                    evidence_path = ROOT / row.get("selection_evidence", registry["evidence"])
                    evidence = json.loads(evidence_path.read_bytes())
                    cohort = selection_binding(evidence, row["selection_run"])
                    self.assertEqual(
                        (cohort["task"], cohort["profile"]), (task, row["profile"])
                    )
                    self.assertEqual(cohort["protocol"], row["protocol"])
                    protocol_file = (
                        ROOT / "configs/protocols" / (row["protocol"] + ".json")
                    )
                    self.assertEqual(
                        hashlib.sha256(protocol_file.read_bytes()).hexdigest(),
                        cohort["protocol_sha256"],
                    )
                    self.assertEqual(
                        cohort["prefix_request_sha256"], row["warm_request_sha256"]
                    )
                warm = json.loads(
                    recipe_bytes(ROOT, row, "warm_request", "warm_request_sha256")
                )
                initial_request(warm)
                self.assertEqual(
                    warm["model"], profiles[row["profile"]]["artifact"]["id"]
                )
                brief = (ROOT / "tasks" / task / "public/task.md").read_text().strip()
                self.assertIn(brief, warm["messages"][1]["content"])
        for field in ("profile", "protocol", "ceiling_seconds"):
            self.assertEqual(
                ladder["contract-codec-a"][field], ladder["contract-codec-b"][field]
            )

    def test_published_recipe_bindings(self):
        launch = json.loads((ROOT / "configs/servers.json").read_bytes())
        for registry, selector in (
            ("delegate-recipes-v1.json", "id"),
            ("frontier-practical-recipes-v1.json", "task"),
        ):
            rows = json.loads((ROOT / "configs" / registry).read_bytes())["recipes"]
            # Anchor historical claims even if a file and its registry digest change
            # together. Paths can move, and additional recipes need no historical row.
            original = json.loads(blob(PUBLIC_SNAPSHOT, f"configs/{registry}"))[
                "recipes"
            ]
            published = {r[selector]: r for r in original}
            names = [r[selector] for r in rows]
            self.assertEqual(
                len(set(names)), len(names), f"duplicate selector in {registry}"
            )
            self.assertFalse(
                published.keys() - set(names),
                f"missing published recipes in {registry}: {published.keys() - set(names)}",
            )
            for row in rows:
                with self.subTest(registry=registry, recipe=row[selector]):
                    historical = published.get(row[selector])
                    if historical:
                        for field in (
                            "profile",
                            "server_config_sha256",
                            "protocol_sha256",
                            "runtime_freeze_sha256",
                        ):
                            self.assertEqual(
                                row[field],
                                historical[field],
                                f"published {field} changed",
                            )
                    catalog = json.loads(
                        recipe_bytes(
                            ROOT, row, "server_config_path", "server_config_sha256"
                        )
                    )
                    protocol = recipe_bytes(
                        ROOT, row, "protocol_path", "protocol_sha256"
                    )
                    recipe_bytes(ROOT, row, "runtime_freeze", "runtime_freeze_sha256")
                    profile = row["profile"]
                    self.assertEqual(launch[profile], catalog[profile])
                    if selector == "task":
                        limits = json.loads(protocol)
                        self.assertEqual(limits["protocol"], row["protocol"])
                        self.assertEqual(
                            limits["task_wall_seconds"], row["task_ceiling_seconds"]
                        )
                        launch_protocol = (
                            ROOT / "configs/protocols" / (row["protocol"] + ".json")
                        )
                        self.assertTrue(
                            protocol == launch_protocol.read_bytes(),
                            f"launch protocol differs from {row['protocol_path']}",
                        )
                        self.assertTrue(
                            (ROOT / "tasks" / row["task"] / "public/task.md").is_file()
                        )

    def test_changed_protocol_copy_fails_its_recorded_digest(self):
        registry = json.loads((ROOT / "configs/delegate-recipes-v1.json").read_bytes())
        row = next(
            r for r in registry["recipes"] if r["id"] == "apprentice-qwen-32k-v1"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            dest = root / row["protocol_path"]
            dest.parent.mkdir(parents=True)
            shutil.copyfile(ROOT / row["protocol_path"], dest)
            original = recipe_bytes(root, row, "protocol_path", "protocol_sha256")
            dest.write_bytes(original + b"\n")
            with self.assertRaisesRegex(
                ValueError, "SHA-256 mismatch for protocol_path"
            ):
                recipe_bytes(root, row, "protocol_path", "protocol_sha256")
