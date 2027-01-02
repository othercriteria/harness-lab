"""Offline preparation keeps upstream grading and task budgets intact."""

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

prepare = import_module("examples.harbor-terminus.prepare")
resources = import_module("examples.harbor-terminus.container_resources")


class HarborOverlayTests(unittest.TestCase):
    def test_pmars_transfers_source_marker_and_installed_executable(self):
        task = "build-pmars"
        source, binary = prepare.TASKS[task]["artifacts"]
        self.assertEqual(source, "/app/pmars-0.9.4")
        self.assertEqual(binary, "/usr/local/bin/pmars")
        marker = prepare.CONTROL_FILE[task]
        self.assertEqual(Path("/app", marker).parent, Path(source))
        probe = import_module("examples.harbor-terminus.control_probe").PROBES[task]
        self.assertIn("apt-get source pmars", probe.setup)
        self.assertIn("sha256sum " + binary, probe.received)
        self.assertIn("command -v pmars", probe.check)

    def test_sqlite_export_requires_a_path_entry_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            tools = work / "bin"
            tools.mkdir()
            for utility in ("cp", "sha256sum"):
                (tools / utility).symlink_to(shutil.which(utility))
            build = work / "sqlite3"
            build.write_bytes(b"fixture, never executed")
            build.chmod(0o755)
            export = work / ".lab-path-sqlite3"

            def collect():
                return subprocess.run(
                    [
                        shutil.which("bash"), "--noprofile", "--norc", "-c",
                        'PATH="$1"; ' + prepare.sqlite_path_export(str(export)),
                        "collect", str(tools),
                    ],
                    cwd=work, env={}, capture_output=True, text=True,
                    timeout=5,
                )

            self.assertEqual(collect().returncode, 0)
            self.assertFalse(export.exists())  # A local build alone is insufficient.
            (tools / "sqlite3").symlink_to(build)
            result = collect()
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(export.is_symlink())
            self.assertEqual(export.read_bytes(), build.read_bytes())
            self.assertIn(hashlib.sha256(build.read_bytes()).hexdigest(), result.stdout)
            self.assertNotEqual(collect().returncode, 0)
            export.unlink()
            export.symlink_to(work / "missing")
            self.assertNotEqual(collect().returncode, 0)
            self.assertFalse((work / "missing").exists())

    def test_container_tool_modules_import_without_the_checkout(self):
        source = Path(__file__).resolve().parents[1] / "harness_lab"
        with tempfile.TemporaryDirectory() as tmp:
            for name in prepare.CONTAINER_TOOL_MODULES:
                target = Path(tmp) / "harness_lab" / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source / name, target)
            result = subprocess.run(
                [sys.executable, "-EBS", "-c",
                 "from harness_lab.tools import read_file, run_checks, png_decoder"],
                cwd=tmp, capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_only_environment_changes_in_legacy_task(self):
        manifest = """artifacts = []
[agent]
timeout_sec = 900
[verifier]
timeout_sec = 321
[environment]
cpus = 1
docker_image = "alexgshaw/raman-fitting:20251031"
allow_internet = true
"""
        result = tomllib.loads(
            prepare.offline_manifest(manifest, "raman-fitting", "wheelhouse-1")
        )
        self.assertEqual(result["artifacts"], [])
        self.assertEqual(result["agent"]["timeout_sec"], 900)
        self.assertEqual(result["verifier"]["timeout_sec"], 321)
        for role, env in (
            ("agent", result["environment"]),
            ("verifier", result["verifier"]["environment"]),
        ):
            self.assertFalse(env["allow_internet"])
            self.assertEqual(
                env["env"],
                {
                    "OPENBLAS_NUM_THREADS": "1",
                    "OMP_NUM_THREADS": "1",
                    "PIP_NO_INDEX": "1",
                    "PIP_DISABLE_PIP_VERSION_CHECK": "1",
                },
            )
            self.assertEqual(
                env["docker_image"], f"harness078/raman-fitting-{role}:wheelhouse-1"
            )
        with self.assertRaises(ValueError):
            prepare.offline_manifest(
                manifest + "\n[verifier.environment]\n", "raman-fitting"
            )

    def test_thread_defaults_are_scoped_and_preserve_explicit_variables(self):
        manifest = """artifacts = []
[verifier]
[environment]
cpus = 1
docker_image = "alexgshaw/{task}:original"
allow_internet = true
[environment.env]
OPENBLAS_NUM_THREADS = "2"
EXTRA = "untouched"
PIP_FIND_LINKS = "/opt/local"
PIP_NO_INDEX = "0"
[solution.env]
"""
        for task in (
            "chess-best-move",
            "distribution-search",
            "largest-eigenval",
            "portfolio-optimization",
            "multi-source-data-merger",
            "gcode-to-text",
            "extract-moves-from-video",
            "video-processing",
            "tune-mjcf",
            "path-tracing",
            "path-tracing-reverse",
            "pytorch-model-recovery",
            "pytorch-model-cli",
            "torch-tensor-parallelism",
            "torch-pipeline-parallelism",
            "make-mips-interpreter",
            "adaptive-rejection-sampler",
            "modernize-scientific-stack",
            "financial-document-processor",
            "bn-fit-modify",
            "fix-git",
        ):
            with self.subTest(task=task):
                source = manifest.format(task=task)
                result = tomllib.loads(prepare.offline_manifest(source, task))
                expected = tomllib.loads(source)["environment"]["env"]
                verifier = result["verifier"]["environment"]
                expected["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
                if task == "fix-git":
                    self.assertEqual(verifier["env"], prepare.OFFLINE_PIP)
                else:
                    expected["OMP_NUM_THREADS"] = "1"
                    ocr = task in (
                        "gcode-to-text",
                        "extract-moves-from-video",
                        "financial-document-processor",
                    )
                    if ocr:
                        expected["OMP_THREAD_LIMIT"] = "1"
                    self.assertEqual(
                        verifier["env"],
                        {
                            **prepare.OFFLINE_PIP,
                            **({"OMP_THREAD_LIMIT": "1"} if ocr else {}),
                            "OPENBLAS_NUM_THREADS": "1",
                            "OMP_NUM_THREADS": "1",
                        },
                    )
                    with self.assertRaisesRegex(ValueError, "thread defaults"):
                        prepare.offline_manifest(
                            source.replace("cpus = 1", "cpus = 4"), task
                        )
                self.assertEqual(result["environment"]["env"], expected)
                self.assertEqual(result["solution"]["env"], {})

    def test_ocr_limit_is_independent_of_numerical_defaults(self):
        manifest = """artifacts = []
[verifier]
[environment]
cpus = 1
docker_image = "alexgshaw/code-from-image:original"
allow_internet = true
[environment.env]
OMP_THREAD_LIMIT = "2"
"""
        result = tomllib.loads(prepare.offline_manifest(manifest, "code-from-image"))
        self.assertEqual(
            result["environment"]["env"],
            prepare.OFFLINE_PIP | {"OMP_THREAD_LIMIT": "2"},
        )
        self.assertEqual(
            result["verifier"]["environment"]["env"],
            prepare.OFFLINE_PIP | {"OMP_THREAD_LIMIT": "1"},
        )
        with self.assertRaisesRegex(ValueError, "OCR thread defaults"):
            prepare.offline_manifest(
                manifest.replace("cpus = 1", "cpus = 2"), "code-from-image"
            )

    def test_keep_task_setup_assertions_and_reward(self):
        bootstrap = """# Install curl
apt-get update
apt-get install -y curl

# Install uv
curl -LsSf https://astral.sh/uv/0.9.5/install.sh | sh
source $HOME/.local/bin/env
"""
        launcher = " \\\n  ".join(
            [
                "uvx",
                "-p 3.13",
                "-w pytest==8.4.1",
                "-w pytest-json-ctrf==0.3.5",
                "pytest",
            ]
        )
        setup = "cp /tests/test.py /app/test.py\n"
        grading = " /tests/test_outputs.py -rA\necho $? > /logs/verifier/grade\n"
        original = bootstrap + setup + launcher + grading
        self.assertEqual(
            prepare.offline_verifier(original),
            setup + "/usr/local/bin/python3.13 -m pytest" + grading,
        )
        git_installer = original.replace(
            "# Install curl\n", "# Install curl and git\n"
        ).replace("install -y curl\n", "install -y curl git\n")
        self.assertEqual(
            prepare.offline_verifier(git_installer, task="merge-diff-arc-agi-task"),
            setup + "/usr/local/bin/python3.13 -m pytest" + grading,
        )
        gcc_installer = original.replace(
            "# Install curl\n", "# Install curl and gcc (gcc needed for compiling new.c in tests)\n"
        ).replace("install -y curl\n", "install -y curl gcc\n")
        self.assertEqual(
            prepare.offline_verifier(gcc_installer, task="extract-elf"),
            setup + "/usr/local/bin/python3.13 -m pytest" + grading,
        )
        self.assertEqual(prepare.TASKS["extract-elf"]["artifacts"], ["/app/extract.js"])
        with self.assertRaises(ValueError):
            prepare.offline_verifier(gcc_installer)
        with self.assertRaises(ValueError):
            prepare.offline_verifier(original, task="extract-elf")
        with self.assertRaises(ValueError):
            prepare.offline_verifier(git_installer)
        with self.assertRaises(ValueError):
            prepare.offline_verifier(original.replace("8.4.1", "9.0.0"))

    def test_mips_removes_only_the_reviewed_installer(self):
        task = "make-mips-interpreter"
        pins = prepare.TASKS[task]["verifier_extra"]
        self.assertEqual(pins, ["numpy==2.3.1", "pillow==11.2.1"])
        bootstrap = (
            "# Install curl\napt-get update\napt-get install -y curl python3-pillow\n\n"
            "# Install uv\ncurl -LsSf https://astral.sh/uv/0.9.5/install.sh | sh\n\n"
            "source $HOME/.local/bin/env\n"
        )
        launcher = " \\\n  ".join(
            [
                "uvx",
                "-p 3.13",
                "-w pytest==8.4.1",
                *(f"-w {p}" for p in pins),
                "-w pytest-json-ctrf==0.3.5",
                "pytest",
            ]
        )
        script = bootstrap + launcher + " /tests/test_outputs.py -rA\n"
        self.assertEqual(
            prepare.offline_verifier(script, pins, task=task),
            "/usr/local/bin/python3.13 -m pytest /tests/test_outputs.py -rA\n",
        )
        for changed in (
            script.replace(" python3-pillow", ""),
            script.replace("2.3.1", "2.3.2"),
        ):
            with self.assertRaises(ValueError):
                prepare.offline_verifier(changed, pins, task=task)

    def test_climate_keeps_both_dependency_options_and_fresh_verifier_stack(self):
        task = "modernize-scientific-stack"
        build = self.prepare_overlay(task)
        self.assertEqual(
            json.loads((build / "overlay.json").read_text())["trial_artifacts"],
            ["/app/analyze_climate_modern.py", "/app/requirements.txt", "/app/pyproject.toml"],
        )
        agent, verifier = (build / "Dockerfile").read_text().split(
            f"FROM {prepare.PYTHON_IMAGE} AS verifier"
        )
        self.assertNotIn("COPY tests", agent)
        self.assertIn("COPY --from=agent /app/climate_analyzer /app/climate_analyzer", verifier)
        self.assertNotIn("COPY --from=agent /usr/local", verifier)
        for pin in prepare.TASKS[task]["verifier_extra"]:
            self.assertIn(pin, verifier)
            self.assertNotIn(pin, agent)

    def test_climate_accepts_only_the_reviewed_dependency_launcher(self):
        task = "modernize-scientific-stack"
        pins = prepare.TASKS[task]["verifier_extra"]
        bootstrap = (
            "# Install curl if not already available\napt-get update\n"
            "apt-get install -y curl\n\n# Install uv\n"
            "curl -LsSf https://astral.sh/uv/0.9.5/install.sh | sh\n\n"
            "source $HOME/.local/bin/env\n"
        )
        launcher = " \\\n  ".join([
            "uvx", "-p 3.13", "-w pytest==8.4.1", *(f"-w {pin}" for pin in pins),
            "-w pytest-json-ctrf==0.3.5", "pytest",
        ])
        tail = " /tests/test_outputs.py -rA\n"
        original = bootstrap + launcher + tail
        self.assertEqual(
            prepare.offline_verifier(original, pins, task=task),
            "/usr/local/bin/python3.13 -m pytest" + tail,
        )
        with self.assertRaises(ValueError):
            prepare.offline_verifier(original.replace("pandas==", "pandas>="), pins, task=task)
        with self.assertRaises(ValueError):
            prepare.offline_verifier(original, pins)

    def test_gpt2_only_transfers_the_c_source(self):
        build = self.prepare_overlay("gpt2-codegolf")
        overlay = json.loads((build / "overlay.json").read_text())
        self.assertEqual(overlay["trial_artifacts"], ["/app/gpt2.c"])

    def test_mips_declares_both_runtime_files_in_the_public_brief(self):
        task = "make-mips-interpreter"
        build = self.prepare_overlay(task, instruction="Implement vm.js.\n")
        paths = json.loads((build / "overlay.json").read_text())["trial_artifacts"]
        self.assertEqual(paths, ["/app/vm.js", "/app/memory.js"])
        brief = (build.parents[1] / "prepared" / task / "instruction.md").read_text()
        self.assertTrue(brief.startswith("Implement vm.js.\n"))
        for path in paths:
            self.assertIn(path, brief)

    def test_merger_verifier_recognizes_only_its_declared_installer(self):
        extra = prepare.TASKS["multi-source-data-merger"]["verifier_extra"]
        self.assertEqual(extra, ["pandas==2.3.3", "pyarrow==22.0.0"])
        bootstrap = (
            "# Install curl\napt-get update\napt-get install -y curl\n\n"
            "# Install uv\ncurl -LsSf https://astral.sh/uv/0.9.5/install.sh | sh\n"
            "\nsource $HOME/.local/bin/env\n"
        )
        launcher = " \\\n  ".join(
            [
                "uvx",
                "-p 3.13",
                "-w pytest==8.4.1",
                "-w pandas==2.3.3",
                "-w pyarrow==22.0.0",
                "-w pytest-json-ctrf==0.3.5",
                "pytest",
            ]
        )
        script = bootstrap + launcher + " /tests/test_outputs.py -rA\n"
        self.assertEqual(
            prepare.offline_verifier(script, extra),
            "/usr/local/bin/python3.13 -m pytest /tests/test_outputs.py -rA\n",
        )
        with self.assertRaises(ValueError):
            prepare.offline_verifier(script)
        with self.assertRaises(ValueError):
            prepare.offline_verifier(
                script.replace("pyarrow==22", "pyarrow==23"), extra
            )

    def prepare_overlay(
        self, task, *, instruction=None, oracle=None, stage_wheels=False, archive=False
    ):
        base = f"alexgshaw/{task}@sha256:{prepare.TASKS[task]['digest']}"
        info = [{"Id": "test", "Config": {"WorkingDir": "/app"}, "RepoDigests": [base]}]
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        source = root / "source"
        (source / "tests").mkdir(parents=True)
        (source / "tests/test.sh").write_text("upstream launcher")
        if archive:
            (source / "environment").mkdir()
            (source / "environment/protected.tar.gz.enc").write_bytes(b"reference")
        if instruction is not None:
            (source / "instruction.md").write_text(instruction)
        if oracle is not None:
            (source / "solution").mkdir()
            (source / "solution/solve.sh").write_text(oracle)
        (source / "task.toml").write_text(
            "artifacts = []\n[verifier]\n[environment]\ncpus = 1\n"
            f'docker_image = "alexgshaw/{task}:test"\nallow_internet = true\n'
        )
        with (
            patch.object(prepare, "offline_verifier", return_value="pytest"),
            patch.object(prepare.subprocess, "run") as run,
            patch.object(
                prepare.subprocess,
                "check_output",
                side_effect=[json.dumps(info), "agent-id", "verifier-id"],
            ),
        ):
            run.return_value.returncode = 0
            prepare.prepare_task(root, task, source, stage_wheels=stage_wheels)

        return root / "build" / task

    def test_c4_stages_only_the_grading_shard_in_verifier(self):
        task = "reshard-c4-data"
        build = self.prepare_overlay(task, instruction="Reshard the sample.\n")
        agent, verifier = (build / "Dockerfile").read_text().split(" AS verifier\n")
        self.assertNotIn("allenai/c4", agent)
        self.assertNotIn("/tests", agent)
        self.assertIn("UV_OFFLINE=1", agent)
        self.assertIn("ADD --checksum=sha256:", verifier)
        self.assertIn("/app/allenai/c4/en/c4-train.00009-of-01024.json.gz", verifier)
        self.assertIn("HF_HUB_OFFLINE=1", verifier)
        self.assertIn("UV_OFFLINE=1", verifier)
        brief = (build.parents[1] / "prepared" / task / "instruction.md").read_text()
        self.assertTrue(brief.startswith("Reshard the sample.\n"))
        for path in json.loads((build / "overlay.json").read_text())["trial_artifacts"]:
            self.assertIn(Path(path).name, brief)

    def test_c4_preserves_pytest_command_without_uv_bootstrap(self):
        task = "reshard-c4-data"
        extra = prepare.TASKS[task]["verifier_extra"]
        launcher = " \\\n  ".join([
            "uvx", "-p 3.13", "-w pytest==8.4.1", "-w datasets==3.6.0",
            "-w tqdm==4.67.1", "-w pytest-json-ctrf==0.3.5", "pytest",
        ])
        args = " --ctrf /logs/verifier/ctrf.json /tests/test_outputs.py -rA\n"
        self.assertEqual(
            prepare.offline_verifier(launcher + args, extra, task=task),
            "/usr/local/bin/python3.13 -m pytest" + args,
        )
        with self.assertRaises(ValueError):
            prepare.offline_verifier(launcher + args, extra)
        with self.assertRaises(ValueError):
            prepare.offline_verifier(launcher.replace("3.6.0", "4.0.0"), extra, task=task)

    def test_pmars_stages_source_only_and_preserves_the_build(self):
        fetch = "# Fetch Debian's pmars source\napt-get source pmars\nmake\n"
        build = self.prepare_overlay(
            "build-pmars",
            instruction="Build from Debian source.",
            oracle="set -eu\n# Enable deb-src for stable\napt-get update\n" + fetch,
        )
        prepared = build.parents[1] / "prepared/build-pmars"
        self.assertEqual(
            (prepared / "solution/solve.sh").read_text(), "set -eu\n" + fetch
        )
        self.assertEqual(
            (prepared / "instruction.md").read_text(), "Build from Debian source."
        )
        agent, verifier = (build / "Dockerfile").read_text().split(" AS verifier\n")
        self.assertIn("source --download-only pmars=0.9.4-1", agent)
        self.assertIn("RUN --network=none apt-get update", agent)
        self.assertIn("chown 10001:10001 /usr/local/bin", agent)
        self.assertNotIn("/opt/debian", verifier)
        self.assertNotIn("chown 10001", verifier)
        with self.assertRaisesRegex(ValueError, "pMARS oracle bootstrap"):
            self.prepare_overlay("build-pmars", oracle=fetch)

    def test_quixbugs_keeps_original_in_both_images_and_only_transfers_fix(self):
        quix = import_module("examples.harbor-terminus.quixbugs")
        task = "quix-find-in-sorted"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            (source / "environment").mkdir(parents=True)
            (source / "environment/find_in_sorted.py").write_text("original")
            (source / "tests").mkdir()
            (source / "tests/test_outputs.py").write_text("private")
            (source / "task.toml").write_text(
                '[task]\nname = "quixbugs/python-find_in_sorted"\n'
                "[agent]\ntimeout_sec = 600\n[verifier]\ntimeout_sec = 600\n"
                "[environment]\nallow_internet = true\n"
            )
            launcher = source / "tests/test.sh"
            launcher.write_text(
                "# Initialize uv and add pytest\nuv init\nuv add pytest pytest-timeout\n\n"
                "if uv run pytest test_outputs.py -v -rA; then echo success; fi\n"
            )
            with self.assertRaisesRegex(ValueError, "installer"):
                prepare.prepare_task(root, task, source)
            with (
                patch.object(
                    quix, "TEST_SH", hashlib.sha256(launcher.read_bytes()).hexdigest()
                ),
                patch.object(prepare, "resolve_image", return_value={"Id": "pinned"}),
                patch.object(prepare.subprocess, "run"),
                patch.object(
                    prepare.subprocess,
                    "check_output",
                    side_effect=["agent", "verifier"],
                ),
            ):
                prepare.prepare_task(root, task, source)
            build = root / "build" / task
            dest = root / "prepared" / task
            prepare.check_preparation_reuse(root, task)
            config = tomllib.loads((dest / "task.toml").read_text())
            for role in ("agent", "verifier"):
                self.assertEqual(config[role]["timeout_sec"], 600)
            for env in (config["environment"], config["verifier"]["environment"]):
                self.assertFalse(env["allow_internet"])
            self.assertEqual(
                json.loads((build / "overlay.json").read_text())["trial_artifacts"],
                ["/app/fixed_find_in_sorted.py"],
            )
            agent, verifier = (
                (build / "Dockerfile").read_text().split("FROM runtime AS verifier")
            )
            for part in (agent, verifier):
                self.assertIn("COPY find_in_sorted.py /app/", part)
            self.assertNotIn("/tests", agent)
            self.assertIn("COPY tests /tests", verifier)
            self.assertEqual((build / "tests/test_outputs.py").read_text(), "private")
            self.assertEqual(
                (build / "tests/test.sh").read_text(),
                "if python -m pytest test_outputs.py -v -rA; then echo success; fi\n",
            )
            self.assertIn("uv init", launcher.read_text())

    def test_terminal_keeps_pytest_and_requires_known_installs(self):
        task = "headless-terminal"
        pins = prepare.TASKS[task]["verifier_extra"]
        script = (
            "# Install curl\napt-get update\napt-get install -y vim\n"
            "check_workdir\n"
            "pip install pytest==8.4.1 requests==2.32.5 pytest-json-ctrf==0.3.5\n"
            "pytest --ctrf report /tests/test_outputs.py -rA\nwrite_reward\n"
        )
        self.assertEqual(
            prepare.offline_verifier(script, pins, task=task),
            "check_workdir\npytest --ctrf report /tests/test_outputs.py -rA\nwrite_reward\n",
        )
        for changed in (script.replace("vim", "nano"), script.replace("2.32.5", "3")):
            with self.assertRaises(ValueError):
                prepare.offline_verifier(changed, pins, task=task)

    def test_sampler_archive_is_only_available_to_the_oracle(self):
        task = "adaptive-rejection-sampler"
        archive = "protected.tar.gz.enc"
        build = self.prepare_overlay(
            task,
            archive=True,
            oracle=f"apt-get update\napt-get install -y openssl\ncp {archive} /app/\n",
        )
        prepared = build.parents[1] / "prepared" / task
        self.assertEqual((prepared / "solution" / archive).read_bytes(), b"reference")
        self.assertFalse((prepared / "environment" / archive).exists())
        self.assertEqual(
            (prepared / "solution/solve.sh").read_text(), f"cp /solution/{archive} /app/\n"
        )
        for stage in (build / "Dockerfile").read_text().split(" AS verifier\n"):
            self.assertIn(f"rm /protected/{archive}", stage)
            self.assertIn("r-base-core", stage)

    def test_parallelism_images_share_cpu_runtime_but_keep_tests_private(self):
        for task, module, pipeline in (
            ("torch-tensor-parallelism", "parallel_linear.py", False),
            ("torch-pipeline-parallelism", "pipeline_parallel.py", True),
        ):
            with self.subTest(task=task):
                build = self.prepare_overlay(task)
                runtime, rest = (build / "Dockerfile").read_text().split("FROM runtime AS agent")
                agent, verifier = rest.split("FROM runtime AS verifier")
                self.assertIn("torch.distributed.is_gloo_available()", runtime)
                self.assertIn("--require-hashes", runtime)
                self.assertEqual("LlamaForCausalLM" in runtime, pipeline)
                self.assertNotIn("/tests", runtime + agent)
                self.assertIn("COPY tests /tests", verifier)
                lock = (build / "torch-parallel-linux-amd64.txt").read_text()
                self.assertIn("torch-2.7.0%2Bcpu-", lock)
                if pipeline:
                    lock = (build / "transformers-parallel-linux-amd64.txt").read_text()
                    self.assertIn("transformers==4.55.0 ", lock)
                receipt = json.loads((build / "overlay.json").read_text())
                self.assertEqual(receipt["trial_artifacts"], [f"/app/{module}"])

    def test_mnist_keeps_the_corpus_private_and_transfers_the_binary(self):
        task = "pytorch-model-cli"
        oracle = (
            "pip install torch==2.7.0 --index-url https://download.pytorch.org/whl/cpu\n"
            "pip install numpy\nexport_weights\napt-get update\n"
            "apt-get install -y build-essential\nbuild\n"
        )
        build = self.prepare_overlay(task, oracle=oracle)
        agent, verifier = (build / "Dockerfile").read_text().split(" AS verifier\n")
        self.assertIn("build-essential", agent)
        self.assertIn("torch-2.7.0%2Bcpu", (build / "torch-parallel-linux-amd64.txt").read_text())
        self.assertNotIn("MNIST", agent)
        self.assertNotIn("/tests", agent)
        self.assertIn("torch-2.7.1%2Bcpu", verifier)
        self.assertIn("torchvision-0.22.1%2Bcpu", verifier)
        self.assertEqual(verifier.count("ADD --checksum=sha256:"), 4)
        self.assertIn("RUN --network=none", verifier)
        self.assertIn("COPY tests /tests", verifier)
        self.assertEqual(
            json.loads((build / "overlay.json").read_text())["trial_artifacts"],
            ["/app/cli_tool", "/app/weights.json", "/app/prediction.txt"],
        )
        solution = build.parents[1] / "prepared" / task / "solution/solve.sh"
        self.assertEqual(solution.read_text(), "export_weights\nbuild\n")
        with self.assertRaisesRegex(ValueError, "oracle setup"):
            self.prepare_overlay(task, oracle=oracle.replace("2.7.0", "2.7.1"))

    def test_mnist_preserves_grading_and_checks_the_cpu_index(self):
        task = "pytorch-model-cli"
        pins = prepare.TASKS[task]["verifier_extra"]
        bootstrap = (
            "# Install curl\napt-get update\napt-get install -y curl ffmpeg libsm6 libxext6\n\n"
            "# Install uv\ncurl -LsSf https://astral.sh/uv/0.9.5/install.sh | sh\n"
            "source $HOME/.local/bin/env\n"
        )
        args = [
            "uvx", "--index https://download.pytorch.org/whl/cpu",
            "--index-strategy unsafe-best-match", "-p 3.13",
            *(f"-w {pin}" for pin in pins), "-w pytest==8.4.1",
            "-w pytest-json-ctrf==0.3.5", "pytest",
        ]
        script = bootstrap + "pwd\n" + " \\\n  ".join(args) + " -v -rA\necho $?\n"
        self.assertEqual(
            prepare.offline_verifier(script, pins, task=task),
            "pwd\n/usr/local/bin/python3.13 -m pytest -v -rA\necho $?\n",
        )
        for changed in ("cpu", "2.7.1", "libsm6"):
            with self.assertRaises(ValueError):
                prepare.offline_verifier(script.replace(changed, "other"), pins, task=task)

    def test_torch_uses_cpu_base_and_grades_only_transferred_weights(self):
        task = "pytorch-model-recovery"
        build = self.prepare_overlay(task)
        agent, verifier = (build / "Dockerfile").read_text().split(" AS verifier\n")
        self.assertNotIn("rm /app/weights.pt", agent)
        self.assertNotIn("COPY --from=deps", verifier)
        self.assertIn("torch==2.7.1", verifier)
        self.assertIn("RUN rm /app/weights.pt\n", verifier)
        self.assertEqual(
            json.loads((build / "overlay.json").read_text())["trial_artifacts"],
            ["/app/model.pt", "/app/weights.pt"],
        )

    def test_corewars_grades_transferred_opponents_without_fallback(self):
        build = self.prepare_overlay("winning-avg-corewars")
        agent, verifier = (build / "Dockerfile").read_text().split(" AS verifier\n")
        self.assertNotIn("rm -r /app/warriors", agent)
        self.assertIn("RUN rm -r /app/warriors", verifier)
        self.assertEqual(
            json.loads((build / "overlay.json").read_text())["trial_artifacts"],
            ["/app/my_warrior.red", "/app/warriors"],
        )

    def test_regex_chess_transfers_only_the_table_and_pins_the_verifier(self):
        build = self.prepare_overlay("regex-chess")
        agent, deps = (build / "Dockerfile").read_text().split(" AS deps\n")
        self.assertNotIn("COPY tests", agent)
        self.assertIn("chess==1.11.2", deps)
        self.assertIn("COPY tests /tests", deps.split(" AS verifier\n")[1])
        self.assertEqual(
            json.loads((build / "overlay.json").read_text())["trial_artifacts"],
            ["/app/re.json"],
        )

    def test_chess_audit_counts_moves_instead_of_distinct_fen_spellings(self):
        audit = import_module("examples.harbor-terminus.audit_regex_chess")
        lookup = {"a b - -": "e2e4", "a b - e3": "e2e4", "b b - -": "e2e3"}
        compare = audit.compare_rows
        self.assertEqual(
            compare("a b - - 0 1\na b - e3 0 1", lookup),
            dict(expected=2, missing=["e2e3"], invalid=0, duplicates=1),
        )
        self.assertEqual(
            compare("b b - - 8 9\na b - e3 0 1", lookup),
            dict(expected=2, missing=[], invalid=0, duplicates=0),
        )
        self.assertEqual(compare("a b - h3 0 1", lookup)["invalid"], 1)

    def test_document_verifier_observes_the_transferred_source_directory(self):
        task = "financial-document-processor"
        build = self.prepare_overlay(
            task,
            oracle="apt-get update && apt-get install -y tesseract-ocr\nuv run document_processor.py\n",
        )
        agent, verifier = (build / "Dockerfile").read_text().split(" AS verifier\n")
        self.assertIn("tesseract-ocr", agent)
        self.assertNotIn("rm -r /app/documents", agent)
        self.assertIn("rm -r /app/documents", verifier)
        self.assertEqual(
            json.loads((build / "overlay.json").read_text())["trial_artifacts"],
            ["/app/documents", "/app/invoices", "/app/other"],
        )

    def test_discovery_overlays_keep_private_tests_out_of_agent(self):
        install = (
            """R -e 'if (!require("remotes")) install.packages("remotes"); """
            """remotes::install_version("remotes", version = "2.5.0"); """
            """remotes::install_version("bnlearn", version = "4.9")'"""
        )
        for task in ("tune-mjcf", "path-tracing", "path-tracing-reverse", "bn-fit-modify"):
            with self.subTest(task=task):
                build = self.prepare_overlay(task, oracle=install + "\nRscript fit.R")
                agent, private = (build / "Dockerfile").read_text().split(" AS deps\n")
                self.assertNotIn("COPY tests", agent)
                self.assertIn("COPY tests /tests", private)
                for pin in prepare.TASKS[task]["verifier_extra"]:
                    self.assertIn(pin, private)
                if task == "tune-mjcf":
                    self.assertIn("RUN rm /app/model_ref.xml", private)
                    self.assertIn(
                        "/app/model_ref.xml", prepare.TASKS[task]["artifacts"]
                    )
                if task == "bn-fit-modify":
                    self.assertIn("ADD --checksum=sha256:", agent)
                    self.assertIn("RUN --network=none R CMD INSTALL", agent)
                    oracle = build.parents[1] / "prepared" / task / "solution/solve.sh"
                    self.assertEqual(oracle.read_text().strip(), "Rscript fit.R")
        with self.assertRaisesRegex(ValueError, "bnlearn oracle"):
            self.prepare_overlay("bn-fit-modify", oracle="unexpected")

    def test_video_processing_keeps_the_test_clip_and_grader_pins_private(self):
        build = self.prepare_overlay("video-processing")
        agent, verifier = (build / "Dockerfile").read_text().split(" AS verifier\n")
        self.assertIn("pillow==11.3.0", agent)
        self.assertIn("toml==0.10.2", agent)
        self.assertNotIn("COPY tests", agent)
        self.assertIn("COPY tests /tests", verifier)
        self.assertIn("toml==0.10.2 opencv-contrib-python==4.11.0.86", verifier)
        self.assertNotIn("pillow", verifier)
        self.assertEqual(
            prepare.TASKS["video-processing"]["artifacts"], ["/app/jump_analyzer.py"]
        )

    def test_chess_preinstalls_oracle_tools_and_transfers_only_the_answer(self):
        bootstrap = (
            "apt install -y stockfish\n"
            "pip3 install numpy==2.3.2 python-chess==1.2.0 --break-system-packages\n"
        )
        body = "python3 solve.py\n"
        task = "chess-best-move"
        build = self.prepare_overlay(task, oracle=bootstrap + body)
        prepared = build.parents[1] / "prepared" / task
        self.assertEqual((prepared / "solution/solve.sh").read_text(), body)
        self.assertEqual(
            (prepared / prepare.AGENT_COMPOSE).read_text(), prepare.BOUNDED_AGENT
        )
        agent, verifier = (build / "Dockerfile").read_text().split(" AS deps\n")
        self.assertIn("asciinema stockfish", agent)
        self.assertIn(bootstrap.splitlines()[1], agent)
        self.assertNotIn("python-chess", verifier)
        self.assertNotIn("stockfish", verifier)
        self.assertEqual(prepare.TASKS[task]["artifacts"], ["/app/move.txt"])
        for changed in (bootstrap * 2, bootstrap.replace("1.2.0", "1.3.0")):
            with self.assertRaisesRegex(ValueError, "chess oracle"):
                self.prepare_overlay(task, oracle=changed + body)

    def test_system_pytest_preserves_invocation_and_rejects_dependency_drift(self):
        install = (
            "pip install pytest==8.4.1 pytest-json-ctrf==0.3.5 --break-system-packages"
        )
        invoke = "python -m pytest --ctrf /logs/verifier/ctrf.json /tests/test_outputs.py -rA\n"
        original = f"{install}\n{invoke}"
        self.assertEqual(prepare.offline_verifier(original, task="largest-eigenval"), invoke)
        for modified in (invoke, original * 2, original.replace("8.4.1", "9.0.0")):
            with self.subTest(modified=modified), self.assertRaises(ValueError):
                prepare.offline_verifier(modified, task="largest-eigenval")
        with self.assertRaises(ValueError):
            prepare.offline_verifier(original)

    def test_eigenvalue_overlay_shares_runtime_but_only_grades_submitted_module(self):
        instruction = (
            "First line.\nYou may install system-wide python packages or even use other "
            "languages, but the entrypoint must be a Python function in /app/eigen.py.\nLast line."
        )
        build = self.prepare_overlay("largest-eigenval", instruction=instruction)
        root = build.parents[1]
        text = (root / "prepared" / build.name / "instruction.md").read_text()
        self.assertEqual((root / "source/instruction.md").read_text(), instruction)
        self.assertTrue(text.startswith("First line.\n"))
        self.assertTrue(text.endswith("\nLast line."))
        self.assertIn("transfers only /app/eigen.py", text)
        self.assertNotIn("eigenpy", text)
        self.assertNotIn("system-wide", text)
        for changed in ("Other contract", instruction * 2):
            with self.assertRaisesRegex(ValueError, "delivery instructions"):
                self.prepare_overlay("largest-eigenval", instruction=changed)
        artifacts = json.loads((build / "overlay.json").read_text())["trial_artifacts"]
        self.assertEqual(artifacts, ["/app/eigen.py"])
        lock = (build / "requirements.lock").read_text()
        for pin in ("numpy==2.3.0", "eigenpy==3.10.3", "pytest==8.4.1"):
            self.assertIn(pin + " --hash=sha256:", lock)
        stages = (build / "Dockerfile").read_text()
        agent, verifier = stages.split("FROM runtime AS verifier")
        self.assertIn("FROM runtime AS agent", agent)
        self.assertIn("import eigenpy", agent)
        self.assertNotIn("COPY tests", agent)
        self.assertNotIn("rm /app/eigen.py", agent)
        self.assertIn("rm /app/eigen.py /app/eval.py", verifier)
        self.assertIn("COPY tests /tests", verifier)

    def test_staged_wheels_remain_available_with_runtime_index_disabled(self):
        build = self.prepare_overlay("raman-fitting", stage_wheels=True)
        dockerfile = (build / "Dockerfile").read_text()
        self.assertIn("pip download", dockerfile)
        self.assertIn("PIP_FIND_LINKS=/opt/wheels", dockerfile)
        manifest = build.parents[1] / "prepared" / build.name / "task.toml"
        env = tomllib.loads(manifest.read_text())["environment"]["env"]
        self.assertEqual(env["PIP_NO_INDEX"], "1")
        self.assertNotIn("PIP_FIND_LINKS", env)

    def test_circuit_verifier_uses_only_the_transferred_gates(self):
        build = self.prepare_overlay("circuit-fibsqrt")
        artifacts = json.loads((build / "overlay.json").read_text())["trial_artifacts"]
        self.assertEqual(artifacts, ["/app/gates.txt"])
        agent, verifier = (build / "Dockerfile").read_text().split(" AS verifier\n")
        self.assertNotIn("rm /app/gates.txt", agent)
        self.assertIn("RUN rm /app/gates.txt", verifier)
        self.assertIn("COPY tests /tests", verifier)

    def test_circuit_supplement_includes_examples_and_unsigned_endpoints(self):
        audit = import_module("examples.harbor-terminus.audit_circuit")
        self.assertEqual(len(audit.INPUTS), len(set(audit.INPUTS)))
        for n, value in (
            (0, 0),
            (208, 377),
            (20000, 1407432322),
            (2**32 - 1, 3091400418),
        ):
            self.assertIn(n, audit.INPUTS)
            self.assertEqual(audit.expected(n), value)
        self.assertEqual(audit.expected(256**2 - 1), 112688866)
        self.assertEqual(audit.expected(256**2), 2723753019)

    def test_portfolio_grades_submitted_binary_and_retains_sources(self):
        build = self.prepare_overlay("portfolio-optimization")
        artifacts = json.loads((build / "overlay.json").read_text())["trial_artifacts"]
        self.assertEqual(
            artifacts[:4],
            [
                "/app/portfolio_optimized.c",
                "/app/portfolio_optimized.py",
                "/app/setup.py",
                "/app/portfolio_optimized_c.cpython-313-x86_64-linux-gnu.so",
            ],
        )
        lock = (build / "requirements.lock").read_text()
        for package in ("numpy==2.3.2", "setuptools==78.1.1"):
            self.assertIn(package + " --hash=sha256:", lock)
        stages = (build / "Dockerfile").read_text()
        self.assertIn(f"FROM {prepare.PYTHON_IMAGE} AS verifier", stages)
        self.assertNotIn("build_ext", stages)
        self.assertEqual(
            (
                build.parents[1] / "prepared" / build.name / prepare.VERIFIER_COMPOSE
            ).read_text(),
            prepare.BOUNDED_VERIFIER,
        )

    def test_distribution_keeps_verifier_numpy_separate(self):
        task = "distribution-search"
        build = self.prepare_overlay(task)
        overlay = prepare.TASKS[task]
        self.assertEqual(overlay["artifacts"], ["/app/dist.npy"])
        self.assertEqual(overlay["verifier_extra"], ["numpy==2.3.0"])
        lock = (build / "requirements.lock").read_text()
        self.assertIn("numpy==2.3.0 --hash=sha256:", lock)
        stages = (build / "Dockerfile").read_text()
        agent, rest = stages.split(" AS wheels\n")
        self.assertIn(f"FROM alexgshaw/{task}@", agent)
        self.assertNotIn("pip install", agent)
        self.assertNotIn("COPY tests", agent)
        self.assertIn(f"FROM {prepare.PYTHON_IMAGE} AS verifier", rest)
        self.assertIn("--require-hashes", rest)
        self.assertIn("WORKDIR /app\nCOPY tests /tests", rest)

    def test_scheduler_transfers_both_inputs_without_verifier_fallback(self):
        task = "llm-inference-batching-scheduler"
        build = self.prepare_overlay(task)
        artifacts = json.loads((build / "overlay.json").read_text())["trial_artifacts"]
        agent, verifier = (build / "Dockerfile").read_text().split(" AS verifier\n")
        inputs = [
            f"/app/task_file/input_data/requests_bucket_{i}.jsonl" for i in (1, 2)
        ]
        plans = [f"/app/task_file/output_data/plan_b{i}.jsonl" for i in (1, 2)]
        self.assertCountEqual(
            [p for p in artifacts if isinstance(p, str)], inputs + plans
        )
        self.assertEqual(prepare.CONTROL_FILE[task], plans[0].removeprefix("/app/"))
        removal = "RUN rm " + " ".join(inputs)
        self.assertIn(removal, verifier.splitlines())
        self.assertNotIn(removal, agent)

    def test_upgrade_retains_transfer_policy_images_and_original_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, target = root / "old", root / "new"
            task = "fix-git"
            old = source / "prepared" / task
            (old / "tests").mkdir(parents=True)
            (old / "tests/test.sh").write_text("run upstream assertions\n")
            (old / "task.toml").write_text(
                '[environment]\ndocker_image="agent:a"\nallow_internet=false\n'
                '[verifier.environment]\ndocker_image="verifier:b"\nallow_internet=false\n'
            )
            build = source / "build" / task
            build.mkdir(parents=True)
            (build / "images.json").write_text('{"agent":"a","verifier":"b"}')
            (build / "overlay.json").write_text('{"trial_artifacts":["/app/out"]}')
            prepare.upgrade_preparation(target, task, source)
            updated = target / "prepared" / task
            self.assertFalse((old / prepare.VERIFIER_COMPOSE).exists())
            self.assertEqual(
                (updated / prepare.VERIFIER_COMPOSE).read_text(),
                prepare.BOUNDED_VERIFIER,
            )
            self.assertEqual(
                (updated / prepare.AGENT_COMPOSE).read_text(), prepare.BOUNDED_AGENT
            )
            self.assertFalse((old / prepare.AGENT_COMPOSE).exists())
            for name in ("task.toml", "tests/test.sh"):
                self.assertEqual(
                    (updated / name).read_bytes(), (old / name).read_bytes()
                )
            derived_build = target / "build" / task
            for name in ("images.json", "overlay.json"):
                self.assertEqual(
                    (derived_build / name).read_bytes(), (build / name).read_bytes()
                )
            receipt = json.loads((derived_build / "derivation.json").read_bytes())
            self.assertEqual(
                set(receipt["original_prepared_files_sha256"]),
                {"task.toml", "tests/test.sh"},
            )
            with self.assertRaisesRegex(ValueError, "fresh destination"):
                prepare.upgrade_preparation(target, task, source)
            with self.assertRaisesRegex(ValueError, "already defines"):
                prepare.upgrade_preparation(root / "another", task, target)
            self.assertFalse((root / "another/prepared").exists())

            compose = old / prepare.VERIFIER_COMPOSE
            compose.write_text(prepare.SERVICE_INIT)
            prepare.upgrade_preparation(root / "from-init", task, source)
            receipt = json.loads(
                (root / "from-init/build" / task / "derivation.json").read_bytes()
            )
            self.assertEqual(receipt["revision"], "container-init-v3")
            self.assertEqual(
                receipt["original_prepared_files_sha256"][
                    str(prepare.VERIFIER_COMPOSE)
                ],
                hashlib.sha256(prepare.SERVICE_INIT.encode()).hexdigest(),
            )
            self.assertEqual(compose.read_text(), prepare.SERVICE_INIT)
            compose.write_text(prepare.BOUNDED_VERIFIER)
            only_agent = root / "from-bounded"
            prepare.upgrade_preparation(only_agent, task, source)
            receipt = json.loads(
                (only_agent / "build" / task / "derivation.json").read_bytes()
            )
            self.assertEqual(
                receipt["updated_files_sha256"],
                {
                    str(prepare.AGENT_COMPOSE): hashlib.sha256(
                        prepare.BOUNDED_AGENT.encode()
                    ).hexdigest()
                },
            )
            agent = old / prepare.AGENT_COMPOSE
            agent.parent.mkdir()
            agent.write_text(prepare.SERVICE_INIT)
            upgraded = root / "from-v2"
            prepare.upgrade_preparation(upgraded, task, source)
            self.assertEqual(agent.read_text(), prepare.SERVICE_INIT)
            self.assertEqual(
                (upgraded / "prepared" / task / prepare.AGENT_COMPOSE).read_text(),
                "services:\n  main:\n    init: true\n    pids_limit: 128\n",
            )
            self.assertEqual(
                json.loads(
                    (upgraded / "build" / task / "derivation.json").read_bytes()
                )["updated_files_sha256"],
                receipt["updated_files_sha256"],
            )
            agent.write_text("services: {main: {init: false}}")
            with self.assertRaisesRegex(ValueError, "custom services"):
                prepare.upgrade_preparation(root / "custom", task, source)
            agent.unlink()
            for custom in ("services: {main: {init: false}}", ""):
                compose.write_text(custom)
                with self.assertRaisesRegex(ValueError, "already defines"):
                    prepare.upgrade_preparation(root / "custom", task, source)
            compose.unlink()
            with (old / "task.toml").open("a") as stream:
                stream.write("cpus = 8\n")
            with self.assertRaisesRegex(ValueError, "already defines"):
                prepare.upgrade_preparation(root / "custom", task, source)

    def test_dispatch_requires_bounded_overlay_unless_reproducing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            task = "log-summary-date-ranges"
            compose = root / "prepared" / task / prepare.VERIFIER_COMPOSE
            compose.parent.mkdir(parents=True)
            for text in (None, prepare.SERVICE_INIT, prepare.BOUNDED_VERIFIER):
                if text is not None:
                    compose.write_text(text)
                with self.assertRaisesRegex(
                    ValueError, "--upgrade-verifier-from"
                ) as error:
                    prepare.check_preparation_reuse(root, task)
                self.assertIn("--exact-preparation", str(error.exception))
                prepare.check_preparation_reuse(root, task, exact_preparation=True)
                prepare.check_preparation_reuse(root, prepare.NATIVE_LAYOUT)
            agent = root / "prepared" / task / prepare.AGENT_COMPOSE
            agent.parent.mkdir()
            agent.write_text(prepare.SERVICE_INIT)
            with self.assertRaisesRegex(ValueError, "--upgrade-verifier-from"):
                prepare.check_preparation_reuse(root, task)
            prepare.check_preparation_reuse(root, task, exact_preparation=True)
            agent.write_text(prepare.BOUNDED_AGENT)
            prepare.check_preparation_reuse(root, task)
            for path in (agent, compose):
                original = path.read_text()
                path.write_text("services: {}")
                with self.assertRaisesRegex(ValueError, "custom services"):
                    prepare.check_preparation_reuse(root, task)
                path.write_text(original)

    def test_agent_pid_budget_requires_docker_and_kernel_agreement(self):
        main = {
            "docker": {"PidsLimit": 128},
            "limits": {"leaf": {"pids.max": "128"}},
            "cgroup": "leaf",
        }
        resources.check_agent_pids(main, 128)
        for limits in ({}, {"pids.max": "max"}, {"pids.max": "256"}):
            with self.assertRaisesRegex(RuntimeError, "PID slots"):
                resources.check_agent_pids({**main, "limits": {"leaf": limits}}, 128)
        with self.assertRaisesRegex(RuntimeError, "PID slots"):
            resources.check_agent_pids({**main, "docker": {"PidsLimit": None}}, 128)

    def test_verifier_checks_kernel_limits_and_distinguishes_pressure_from_denial(self):
        limits = {
            "cpu.max": "200000 100000",
            "memory.max": str(4 << 30),
            "memory.swap.max": "0",
            "pids.max": "256",
        }
        sample = {"cgroup": "main", "limits": {"main": limits}}
        resources.check_limits(sample, 2, 4, 256)
        for key in limits:
            with patch.dict(limits, {key: "max 100000" if key == "cpu.max" else "max"}):
                with self.assertRaisesRegex(RuntimeError, "cgroup limits"):
                    resources.check_limits(sample, 2, 4, 256)
        stats = {"memory.events": {"max": 12, "high": 2}, "pids.events": {"max": 0}}
        self.assertEqual(resources.denials(stats), [])
        stats["memory.events"]["oom_kill"] = 1
        stats["pids.events"]["max"] = 3
        self.assertEqual(resources.denials(stats), ["oom_kill", "pids.max"])

    def test_service_evidence_omits_environment_and_reports_ancestors(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            leaf = root / "docker" / "container"
            leaf.mkdir(parents=True)
            (root / "docker" / "memory.max").write_text("1000")
            (leaf / "memory.max").write_text("max")
            (leaf / "memory.events").write_text("oom 0\n")
            (leaf / "pids.events").write_text("max 1\n")
            info = {
                "State": {"Pid": 100},
                "Config": {
                    "Env": ["SENSITIVE=private-value"],
                    "Labels": {"com.docker.compose.service": "main"},
                },
                "HostConfig": {"PidsLimit": 16},
                "Image": "image",
                "Id": "id",
            }
            with (
                patch.object(resources, "CGROUP", root),
                patch.object(resources, "group", return_value=leaf),
            ):
                entry = resources.service_record(info, root / "controller")
            self.assertNotIn("private-value", json.dumps(entry))
            self.assertFalse(entry["under_controller_cgroup"])
            self.assertEqual(entry["limits"]["docker"]["memory.max"], "1000")
            self.assertEqual(entry["start"]["pids.events"]["max"], 1)


class ReasoningReplayTests(unittest.TestCase):
    def test_default_replay_and_explicit_historical_settings(self):
        replay = import_module("examples.harbor-terminus.replay_reasoning")
        block = "\n\n".join(str(i) + " paragraph" * 22 for i in range(16)) + "\n\n"
        hit = replay.first_repeat(block * 3)
        self.assertEqual((hit["period_paragraphs"], hit["copies"]), (16, 3))
        self.assertIsNone(replay.first_repeat(block * 5, min_copies=6, inline=False))
        self.assertIsNone(
            replay.first_repeat(block * 6, 12, min_copies=6, inline=False)
        )
        self.assertEqual(replay.first_repeat(block * 6, min_copies=6)["copies"], 6)


class PiRequestTests(unittest.TestCase):
    def test_native_agent_then_tool_free_compaction(self):
        pi = import_module("examples.harbor-terminus.pi_runner")
        opts = dict(model="test", sampling={"seed": 42}, warm=False, max_tokens=8192)
        data = {
            "model": "test",
            "tools": [{"function": {"name": name}} for name in sorted(pi.TOOLS)],
        }
        self.assertEqual(pi.model_request(data, first=True, **opts)["max_tokens"], 8192)
        summary = {"model": "test", "max_completion_tokens": 300}
        payload = pi.model_request(summary, first=False, **opts)
        self.assertNotIn("tools", payload)
        self.assertNotIn("max_completion_tokens", payload)
        self.assertEqual((payload["max_tokens"], payload["seed"]), (300, 42))
        with self.assertRaises(ValueError):
            pi.model_request(summary, first=True, **opts)
        with self.assertRaises(ValueError):
            pi.model_request(
                {**data, "tools": [{"function": {"name": "extra"}}]},
                first=False,
                **opts,
            )


class HarborBudgetTests(unittest.TestCase):
    def test_december_profiles_use_registered_sampling_on_admitted_runners(self):
        profile = import_module("examples.harbor-terminus.worker_profile")
        registry = json.loads((profile.LAB / "configs/servers.json").read_bytes())
        for recipe in (
            "nemotron-labs-cascade3-q4km-b13494-32k",
            "nemotron-labs-cascade3-q4km-b13494-32k-instruct",
            "nemochonk-nano-mxfp4-b13494-32k-low-cache",
            profile.GLIMMER_DFLASH,
            "qwen4-35b-iq4xs-32k-low-mtp2",
            "swift-inkling-iq4nl-32k-dspark2-medium",
            "daisyrose-27b-q4kxl-32k-medium",
            "inkling-iq4nl-b13171-32k-dspark-n2",
            "inkling-iq4nl-b13171-32k-dspark-n7",
            "inkling-iq4nl-b13171-32k-dflash2-n7",
            "swift-inkling-iq4nl-b13171-32k-dspark-n7",
            "daisyrose-27b-q4kxl-32k-medium-b13171-mtp2",
            "tml-varloop-iq4nl-32k-pass3-zero-budget",
        ):
            with self.subTest(recipe=recipe):
                self.assertEqual(
                    profile.model_name(recipe), registry[recipe]["artifact"]["id"]
                )
                profile.validate_runner(recipe, "worker")
                for runner in (None, "terminus-2", "pi"):
                    if runner == "terminus-2" and recipe == profile.GLIMMER_DFLASH:
                        profile.validate_runner(recipe, runner)
                        continue
                    if runner == "pi" and recipe in (
                        profile.INKLING_DSPARK7_PROFILES[0],
                        profile.SWIFT_DSPARK7_PROFILES[0],
                        profile.DAISYROSE_MTP,
                        profile.QWEN4_MTP,
                        profile.GLIMMER_DFLASH,
                    ):
                        profile.validate_runner(recipe, runner)
                        continue
                    with self.assertRaises(ValueError):
                        profile.validate_runner(recipe, runner)
                limits = {
                    "reasoning_budget_tokens": 2048,
                    "reasoning_deadline": {},
                    "context_capacity_tokens": 32768,
                }
                self.assertEqual(
                    profile.worker_inference(recipe, limits),
                    registry[recipe]["sampling"],
                )
                expected = {"context_capacity_tokens": 32768}
                if recipe == profile.DAISYROSE_MTP:
                    expected["native_checkpoint_cap"] = True
                self.assertEqual(limits, expected)

    def test_terminus_sampling_matches_glimmer_and_preserves_historical_defaults(self):
        profile = import_module("examples.harbor-terminus.worker_profile")
        recipe = profile.GLIMMER_DFLASH
        warm, extra = profile.terminus_sampling(recipe)
        self.assertNotIn("temperature", extra)
        self.assertEqual({"temperature": warm["temperature"], **extra}, warm)
        self.assertEqual(warm, profile.registered_profile(recipe)["sampling"])
        for old in (profile.QWEN_PROFILE, profile.INKLING_PROFILE):
            self.assertEqual(profile.terminus_sampling(old), ({"temperature": 0.6}, {}))
        with self.assertRaises(ValueError):
            profile.terminus_sampling(recipe + "-vision")

    def test_larger_context_keeps_the_smaller_worker_recipe(self):
        profile = import_module("examples.harbor-terminus.worker_profile")
        registry = json.loads((profile.LAB / "configs/servers.json").read_bytes())
        for recipe in (
            "inkling-iq4nl-b13171-64k-dspark-n7",
            "swift-inkling-iq4nl-b13171-64k-dspark-n7",
            "tml-varloop-iq4nl-64k-pass3-zero-budget",
        ):
            with self.subTest(recipe=recipe):
                base = recipe.replace("64k", "32k")
                self.assertEqual(profile.model_name(recipe), profile.model_name(base))
                profile.validate_runner(recipe, "worker")
                with self.assertRaises(ValueError):
                    profile.validate_runner(recipe, "terminus-2")
                self.assertEqual(
                    profile.loop_policy("worker", base),
                    profile.loop_policy("worker", recipe),
                )
                limits = {"reasoning_budget_tokens": 2048, "reasoning_deadline": {}}
                sampling = profile.worker_inference(recipe, limits)
                self.assertEqual(limits, {"context_capacity_tokens": 65536})
                self.assertEqual(sampling, registry[base]["sampling"])
                expected = registry[base]
                args = expected["server_args"]
                self.assertEqual(args.count("--ctx-size"), 1)
                self.assertEqual(args[args.index("--parallel") + 1], "1")
                args[args.index("--ctx-size") + 1] = "65536"
                self.assertEqual(registry[recipe], expected)

    def test_gpt_oss_uses_qualified_worker_inference_for_warm_and_scored_calls(self):
        profile = import_module("examples.harbor-terminus.worker_profile")
        recipe = profile.GPT_OSS_LOW_PROFILE
        profile.validate_runner(recipe, "worker")
        for runner in (None, "pi", "terminus-2"):
            with self.subTest(runner=runner), self.assertRaises(ValueError):
                profile.validate_runner(recipe, runner)
        protocol = json.loads(
            (
                profile.LAB / "configs/recipe-inputs/166f69c7c3ef2da7-protocol.json"
            ).read_bytes()
        )
        limits = dict(protocol)
        sampling = profile.worker_inference(recipe, limits)
        self.assertEqual(profile.model_name(recipe), "gpt-oss-120b-mxfp4")
        self.assertEqual(limits["context_capacity_tokens"], 24576)
        self.assertEqual(limits["reasoning_budget_tokens"], 1024)
        self.assertEqual(limits["reasoning_deadline"]["decode_tokens_per_second"], 30)
        self.assertTrue(limits["require_tool_call"])
        self.assertEqual(limits["max_tool_calls_per_response"], 1)
        self.assertEqual(limits["fresh_context"], protocol["fresh_context"])
        self.assertEqual(sampling["temperature"], 1.0)
        self.assertEqual(sampling["top_k"], 0)
        for recipe in (profile.QWEN_PROFILE, profile.INKLING_LOW_PROFILE):
            limits = dict(protocol)
            self.assertEqual(
                profile.worker_inference(recipe, limits), {"temperature": 0.6}
            )
            self.assertEqual(
                "reasoning_budget_tokens" in limits, recipe == profile.QWEN_PROFILE
            )

    def test_accelerated_inkling_windows_match_the_server_and_keep_worker_budgets(self):
        profile = import_module("examples.harbor-terminus.worker_profile")
        registry = json.loads((profile.LAB / "configs/servers.json").read_bytes())
        protocol = json.loads(
            (
                profile.LAB / "configs/recipe-inputs/166f69c7c3ef2da7-protocol.json"
            ).read_bytes()
        )
        baseline = dict(protocol)
        profile.worker_inference(profile.INKLING_LOW_PROFILE, baseline)
        combinations = set()
        for recipe in profile.ACCELERATED_INKLING:
            with self.subTest(recipe=recipe):
                args = registry[recipe]["server_args"]
                capacity = int(args[args.index("--ctx-size") + 1])
                template = json.loads(args[args.index("--chat-template-kwargs") + 1])
                combinations.add((capacity, template["reasoning_effort"]))
                limits = dict(protocol)
                self.assertEqual(
                    profile.worker_inference(recipe, limits), {"temperature": 0.6}
                )
                self.assertEqual(
                    limits, baseline | {"context_capacity_tokens": capacity}
                )
                profile.validate_runner(recipe, "worker")
                if capacity == 65536:
                    for runner in ("terminus-2", "pi", None):
                        with self.assertRaises(ValueError):
                            profile.validate_runner(recipe, runner)
        self.assertEqual(
            combinations, {(n, e) for n in (32768, 65536) for e in ("low", "medium")}
        )

    def test_flash_next_uses_only_the_mapped_native_worker_recipe(self):
        profile = import_module("examples.harbor-terminus.worker_profile")
        recipe = profile.FLASH_NEXT_PROFILE
        for runner in ("worker", "worker-control"):
            profile.validate_runner(recipe, runner)
        for runner in (None, "pi", "terminus-2", "oracle"):
            with self.subTest(runner=runner), self.assertRaises(ValueError):
                profile.validate_runner(recipe, runner)
        self.assertNotIn("flash-next-32k", profile.MODEL_PROFILES)
        self.assertEqual(profile.model_name(recipe), "qwen38-flash-next")
        limits = json.loads(
            (
                profile.LAB / "configs/recipe-inputs/166f69c7c3ef2da7-protocol.json"
            ).read_bytes()
        )
        self.assertEqual(
            profile.worker_inference(recipe, limits),
            {
                "temperature": 1.0,
                "top_p": 0.95,
                "top_k": 20,
                "min_p": 0.0,
                "presence_penalty": 0.0,
                "repeat_penalty": 1.0,
            },
        )
        self.assertEqual(limits["context_capacity_tokens"], 32768)
        self.assertNotIn("reasoning_budget_tokens", limits)
        self.assertNotIn("reasoning_deadline", limits)
        self.assertFalse(limits.get("require_tool_call"))
        self.assertFalse(profile.loop_policy("worker", recipe)["reasoning_loop"])

    def test_cancellation_requires_qualified_single_slot_binary(self):
        profile = import_module("examples.harbor-terminus.worker_profile")
        registry = json.loads((profile.LAB / "configs/servers.json").read_bytes())
        qualified = profile.supports_cancellation_accounting
        for name in profile.MODEL_PROFILES:
            with self.subTest(name=name):
                config = profile.registered_profile(name)
                self.assertEqual(
                    qualified(name, config), name in profile.RECOVERY_PROFILES
                )
                if name not in profile.RECOVERY_PROFILES:
                    self.assertFalse(
                        qualified(name, registry[profile.INKLING_DSPARK7_PROFILES[0]])
                    )
                    continue
                other = (
                    profile.INKLING_LOW_PROFILE
                    if name not in profile.ACCELERATED_INKLING
                    else profile.INKLING_DSPARK7_PROFILES[0]
                )
                self.assertFalse(qualified(name, registry[other]))
                for key in ("binary", "binary_sha256", "backend_revision"):
                    self.assertFalse(qualified(name, config | {key: "unknown"}))
                for args in (
                    ["--parallel", "1"],
                    ["--metrics", "--parallel", "2"],
                    ["--metrics", "--parallel", "1", "-np", "2"],
                    ["--metrics", "--parallel", "1", "--parallel=2"],
                ):
                    self.assertFalse(qualified(name, config | {"server_args": args}))

    def test_worker_budget_and_recovery_bounds(self):
        from harness_lab.context.recovery import validate_policy

        profile = import_module("examples.harbor-terminus.worker_profile")
        self.assertEqual(profile.DEFAULT_WORKER_RESETS, 12)
        limits = json.loads(
            (profile.LAB / "configs/recipe-inputs/166f69c7c3ef2da7-protocol.json").read_bytes()
        )
        limits["fresh_context"]["max_resets"] = profile.DEFAULT_WORKER_RESETS
        validate_policy(limits)
        limits["fresh_context"]["max_resets"] += 1
        with self.assertRaisesRegex(ValueError, "resets"):
            validate_policy(limits)

    def test_runner_specific_overrides(self):
        profile = import_module("examples.harbor-terminus.worker_profile")
        self.assertEqual(
            profile.budget_arguments("worker", 131072, None),
            ["--worker-total-tokens", "131072"],
        )
        self.assertEqual(
            profile.budget_arguments("pi", None, 2048),
            ["--pi-reasoning-tokens", "2048"],
        )
        self.assertEqual(
            profile.budget_arguments("pi", None, 0), ["--pi-reasoning-tokens", "0"]
        )
        self.assertEqual(profile.budget_arguments("terminus-2", None, None), [])
        self.assertEqual(
            (
                profile.default_call_limit(240),
                profile.default_call_limit(899),
                profile.default_call_limit(900),
            ),
            (128, 128, 256),
        )
        self.assertEqual(
            profile.budget_arguments("worker", None, None, 64, 128),
            ["--worker-request-limit", "64", "--worker-tool-limit", "128"],
        )
        self.assertEqual(profile.DEFAULT_WORKER_TOTAL_TOKENS, 196608)
        self.assertEqual(
            profile.budget_arguments("worker", None, None, 64),
            ["--worker-request-limit", "64"],
        )
        for runner, limit in [("worker", 0), ("terminus-2", 128)]:
            with self.assertRaises(ValueError):
                profile.budget_arguments(runner, None, None, limit)
        self.assertEqual(
            profile.model_name(profile.INKLING_LOW_PROFILE),
            profile.model_name(profile.INKLING_DSPARK_PROFILE),
        )
        for runner, total, reasoning in (
            ("worker", None, 2048),
            ("pi", 131072, None),
            ("pi", None, -1),
        ):
            with self.assertRaises(ValueError):
                profile.budget_arguments(runner, total, reasoning)

    def test_pi_sampling_retains_each_models_default(self):
        pi = import_module("examples.harbor-terminus.pi_runner")
        self.assertNotIn("reasoning_budget_tokens", pi.qwen_sampling(42, False))
        self.assertEqual(pi.qwen_sampling(42, True)["reasoning_budget_tokens"], 2048)
        self.assertEqual(
            pi.qwen_sampling(42, False, 2048)["reasoning_budget_tokens"], 2048
        )


class AccountControls(unittest.TestCase):
    probes = import_module("examples.harbor-terminus.control_probe")

    def test_registered_targets_and_fresh_account(self):
        for task in self.probes.PROBES:
            with self.subTest(task=task):
                actions = self.probes.actions(task, prepare.CONTROL_FILE[task])
                self.assertEqual(actions[0][0], "bash")
                self.assertEqual(actions[4][0], "run_checks")
                for index in (0, 4):
                    self.assertIn('test "$(id -u)" = 10001', actions[index][1]["command"])
                self.assertIn("test -s /tmp/control-pid", actions[4][1]["command"])
                self.assertEqual(actions[5][1]["evidence"][0]["observation_id"], "o0005")

    def test_marker_does_not_excuse_a_failed_phase_or_missing_identity(self):
        ok = dict(returncode=0, output="")
        marker = dict(returncode=0, output="after\n")
        validate = self.probes.validate
        validate("prove-plus-comm", ok, ok, marker)
        for index in range(3):
            for error in (dict(returncode=1), dict(exception_info="timeout")):
                phases = [ok, ok, marker]
                phases[index] = phases[index] | error
                with self.assertRaises(RuntimeError):
                    validate("prove-plus-comm", *phases)
        for task, expected in (
            ("fix-git", "a" * 40),
            ("merge-diff-arc-agi-task", "a" * 40 + "\n" + "b" * 40),
            ("sqlite-with-gcov", "c" * 64),
            ("build-pmars", "e" * 64),
            ("pytorch-model-cli", "d" * 64),
        ):
            with self.subTest(task=task):
                check = dict(returncode=0, output=expected + "\n")
                proof = dict(returncode=0, output=expected + "\nafter\n")
                validate(task, ok, check, proof)
                with self.assertRaises(RuntimeError):
                    validate(task, ok, ok, marker)
                with self.assertRaises(RuntimeError):
                    validate(task, ok, check, proof | {"output": expected[:-1] + "0\nafter\n"})
                with self.assertRaises(RuntimeError):
                    validate(task, ok, check, proof | {"output": expected + "\nbefore\n"})


class AnswerFileOverlayTests(unittest.TestCase):
    def test_aime_preserves_original_grader_without_data_or_agent_mounts(self):
        adapter = import_module("examples.harbor-terminus.answer_file")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            (source / "tests").mkdir(parents=True)
            (source / "tests/test_outputs.py").write_bytes(b"private")
            (source / "environment").mkdir()
            (source / "environment/Dockerfile").write_bytes(b"upstream")
            (source / "task.toml").write_text(
                '[task]\nname="aime/60"\n[agent]\ntimeout_sec=3000\n'
                "[verifier]\ntimeout_sec=3000\n[environment]\nallow_internet = true\n"
            )
            with self.assertRaisesRegex(ValueError, "AIME"):
                prepare.prepare_task(root, "aime-60", source)
            with (
                patch.object(
                    adapter, "AIME_DOCKERFILE", hashlib.sha256(b"upstream").hexdigest()
                ),
                patch.object(prepare, "resolve_image", return_value={"Id": "base"}),
                patch.object(prepare, "build_images") as build,
            ):
                prepare.prepare_task(root, "aime-60", source)
            config = tomllib.loads(build.call_args.args[4])
            self.assertEqual(config["agent"]["timeout_sec"], 3000)
            self.assertEqual(config["verifier"]["timeout_sec"], 3000)
            self.assertFalse(config["environment"]["allow_internet"])
            self.assertFalse(config["verifier"]["environment"]["allow_internet"])
            self.assertEqual(prepare.TASKS["aime-60"]["artifacts"], ["/app/answer.txt"])
            stage = root / "build/aime-60"
            self.assertEqual((stage / "tests/test_outputs.py").read_bytes(), b"private")
            agent, verifier = (
                (stage / "Dockerfile").read_text().split("FROM runtime AS verifier")
            )
            self.assertNotIn("COPY", agent)
            self.assertNotIn("RUN", agent)
            self.assertIn("COPY tests /tests", verifier)
