"""Registration must verify the environment that the detached job will launch."""

import ast
import json
import shutil
import tempfile
import unittest
from importlib.util import resolve_name
from pathlib import Path

from harness_lab.delegation.artifacts import create_snapshot, digest, encoded
from harness_lab.delegation.receipt import file_manifest, sha, verify_package

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "harness_lab"


def imports(path):
    """Include imports inside functions and resolve relative and package imports."""
    package = ".".join(path.parent.relative_to(ROOT).parts)
    for node in ast.walk(ast.parse(path.read_bytes())):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = resolve_name("." * node.level + (node.module or ""), package)
            yield base
            yield from (f"{base}.{alias.name}" for alias in node.names)


class DelegatedModuleTests(unittest.TestCase):
    def test_selection_matches_job_imports(self):
        # Registration strips test libraries and behavioral gates. The job always
        # runs a delegated model trial, never a ladder, reference or continuation.
        outside_job = {
            "delegation/cli.py": {"delegation.prepare"},
            "delegation/job.py": {"delegation.package"},
            "runtime/protocol.py": {"runtime.python_test_library"},
            "runtime/sandbox.py": {"runtime.python_test_library"},
            # Image observations are currently admitted only for ladder and Harbor.
            "runtime/coding_agent.py": {"tools.vision"},
            "tools/menu.py": {"tools.vision"},
            "runtime/campaign.py": {"task_graders.reservation"},
            "runtime/trial.py": {
                "runtime.ladder_images",
                "tools.vision",
                "runtime.python_test_library",
                "runtime.reference_model",
                "context.continuation",
                "verification.git",
                "verification.git_task",
                "verification.behavioral",
                "verification.test_delivery",
                "verification.write_scope",
                "task_graders.release_channel",
                "task_graders.reservation",
            },
        }
        modules = {
            ".".join(path.relative_to(ROOT).with_suffix("").parts).removesuffix(
                ".__init__"
            ): path
            for path in PACKAGE.rglob("*.py")
        }
        scripts = (PACKAGE / "delegated-entrypoints.txt").read_text().splitlines()
        pending = [ROOT / "scripts" / name for name in scripts]
        # Executed by filename, including the bootstrap for scripts/ launches.
        pending += [
            PACKAGE / name
            for name in (
                "__init__.py",
                "inference/backend_tcp.py",
                "runtime/sandbox_worker.py",
            )
        ]
        visited = set()
        while pending:
            path = pending.pop()
            if path in visited:
                continue
            visited.add(path)
            if path.is_relative_to(PACKAGE):
                pending.append(path.parent / "__init__.py")
            excluded = outside_job.get(
                path.relative_to(ROOT).as_posix().removeprefix("harness_lab/"), ()
            )
            for name in imports(path):
                if (
                    name in modules
                    and name.removeprefix("harness_lab.") not in excluded
                ):
                    pending.append(modules[name])
        selected = (PACKAGE / "delegated-modules.txt").read_text().splitlines()
        required = {
            p.relative_to(PACKAGE).as_posix()
            for p in visited
            if p.is_relative_to(PACKAGE)
        }
        self.assertEqual(selected, sorted(required))
        self.assertFalse(
            required - set((PACKAGE / "runtime-files.txt").read_text().splitlines())
        )


class RuntimeBindingTests(unittest.TestCase):
    def test_checkout_relocation_and_external_dependencies(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            old, active = (root / name / ".venv" for name in ("archive", "public"))
            external = root / "backend"
            external.write_bytes(b"backend")
            for env in (old, active):
                (env / "bin").mkdir(parents=True)
                (env / "bin/python").write_bytes(b"interpreter")
                (env / "module.py").write_bytes(b"module")
            stage = root / "packages" / "stage"
            (stage / "runtime").mkdir(parents=True)
            (stage / "runtime/.venv").symlink_to(active)
            snapshot = create_snapshot(root, ["backend"], ["backend"], stage / "source")
            task = stage / "runtime/tasks/delegated-task"
            shutil.copytree(stage / "source/public", task / "public")
            shutil.copytree(stage / "source", task / "private/snapshot")
            record = {
                "files": file_manifest(stage),
                "snapshot_id": snapshot["snapshot_id"],
                "venv": str(active),
                "runtime_dependencies": {
                    str(p): sha(p) for p in (old / "bin/python", old / "module.py", external)
                },
            }
            identifier = digest(encoded(record))
            (stage / "package.json").write_text(json.dumps(record))
            stage.rename(stage.with_name(identifier))

            (active / "module.py").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "Changed harness dependency"):
                verify_package(identifier, root)
            (active / "module.py").write_bytes(b"module")
            old.rename(root / "unavailable")
            self.assertEqual(verify_package(identifier, root)[1], record)
            external.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "Changed harness dependency"):
                verify_package(identifier, root)
