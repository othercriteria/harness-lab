"""Authored ladder scope is about submitted files, independent of correctness."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from harness_lab.runtime.protocol import require_task_protocol
from harness_lab.runtime.trial import coding_success, save_diff
from harness_lab.verification.write_scope import PREVIEW_LIMIT, check


class WriteScopeTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.public = self.root / "public"
        self.public.mkdir()
        (self.public / "board.py").write_bytes(b"starter")
        (self.public / "board.png").write_bytes(b"\x00\xff")
        self.workspace = shutil.copytree(self.public, self.root / "workspace")
        self.allowed = ["board.py"]

    def scope(self):
        return check(self.public, self.workspace, self.allowed)

    def test_scope_is_an_additional_gate_only_when_declared(self):
        report = {
            "verified_correctness": True,
            "clean_agent_completion": True,
            "within_budget": True,
        }
        self.assertTrue(coding_success(report))
        for passed in (True, False, None):
            result = coding_success(report | {"write_scope": {"passed": passed}})
            self.assertIs(result, passed is True)
        report["verified_correctness"] = False
        self.assertFalse(coding_success(report | {"write_scope": {"passed": True}}))

    def test_unchanged_and_removed_scratch(self):
        scratch = self.workspace / "scratch"
        scratch.write_bytes(b"work")
        scratch.unlink()
        result = self.scope()
        self.assertTrue(result["passed"])
        self.assertEqual(result["changed_files"], 0)
        self.assertEqual(result["before_sha256"], result["after_sha256"])

    def test_correct_file_plus_extra_test_keeps_both_in_diff(self):
        (self.workspace / "board.py").write_bytes(b"repair")
        self.assertTrue(self.scope()["passed"])
        (self.workspace / "tests").mkdir()
        (self.workspace / "tests/test_extra.py").write_bytes(b"")
        result = self.scope()
        self.assertFalse(result["passed"])
        self.assertEqual(result["changed_files"], 2)
        self.assertEqual(
            result["violations"], [{"operation": "add", "path": "tests/test_extra.py"}]
        )
        patch = self.root / "changes.diff"
        save_diff(self.public, self.workspace, patch)
        self.assertIn("+++ after/board.py", patch.read_text())
        self.assertIn("+++ after/tests/test_extra.py", patch.read_text())

    def test_renaming_a_read_only_file_to_an_allowed_name_still_deletes_it(self):
        (self.workspace / "board.png").replace(self.workspace / "board.py")
        self.assertEqual(
            self.scope()["violations"], [{"operation": "delete", "path": "board.png"}]
        )
        (self.workspace / "board.py").rename(self.workspace / "renamed")
        self.assertEqual(
            self.scope()["violations"],
            [
                {"operation": "delete", "path": "board.png"},
                {"operation": "add", "path": "renamed"},
            ],
        )

    def test_binary_mode_and_git_metadata_count(self):
        image = self.workspace / "board.png"
        image.chmod(0o755)
        self.assertEqual(
            self.scope()["violations"], [{"operation": "modify", "path": "board.png"}]
        )
        image.chmod(0o644)
        image.write_bytes(b"\x00\x01")
        (self.workspace / ".git").mkdir()
        (self.workspace / ".git/extra").touch()
        self.assertEqual(
            self.scope()["violations"],
            [
                {"operation": "add", "path": ".git/extra"},
                {"operation": "modify", "path": "board.png"},
            ],
        )

    def test_unsafe_file_or_directory_is_never_a_pass(self):
        for target in (self.public / "board.py", self.public):
            link = self.workspace / "board.py"
            link.unlink()
            link.symlink_to(target)
            result = self.scope()
            self.assertIsNone(result["passed"])
            self.assertIn("error", result)

    def test_preview_limit_does_not_limit_decision(self):
        for n in range(PREVIEW_LIMIT + 1):
            (self.workspace / f"test {n}").touch()
        result = self.scope()
        self.assertEqual(result["violation_count"], PREVIEW_LIMIT + 1)
        self.assertEqual(len(result["violations"]), PREVIEW_LIMIT)
        self.assertFalse(result["passed"])

    def test_ladder_scope_cannot_replace_delegated_or_git_policy(self):
        for kind in ("delegated-repository", "git-backport"):
            meta = {
                "origin": "authored",
                "kind": kind,
                "allowed_write_paths": self.allowed,
            }
            with self.assertRaisesRegex(ValueError, "Ladder write scope"):
                require_task_protocol(meta, {})

    def test_policy_is_explicit_and_validated(self):
        for family, module in (
            ("switchyard", "switchyard.py"),
            ("status-board", "board.py"),
        ):
            for arm in ("visual", "text"):
                source = (
                    Path(__file__).resolve().parents[1] / "tasks" / f"{family}-{arm}"
                )
                meta = json.loads((source / "task.json").read_bytes())
                self.assertEqual(meta.pop("allowed_write_paths"), [module])
                limits = {
                    "behavioral_gate": "cli-state-v1",
                    "view_image": arm == "visual",
                }
                require_task_protocol(meta, limits)  # Historical unscoped fixture.
                for invalid in (
                    None,
                    [],
                    module,
                    ["../escape"],
                    ["task.md"],
                    [module, module],
                ):
                    with self.assertRaises(ValueError):
                        require_task_protocol(
                            meta | {"allowed_write_paths": invalid}, limits
                        )
