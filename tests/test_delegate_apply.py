"""Reviewed application checks data and stale inputs without executing candidates."""

import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import delegate_apply as application
import delegate_landing as landing
import delegate_stage as staging
from harness_lab.delegation.artifacts import create_snapshot, digest, encoded, export_candidate
from delegate_job import atomic, read


class ApplyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        (self.repo / "guide.md").write_text("original")
        (self.repo / "context.md").write_text("context")
        self.package = self.root / "package"
        self.package.mkdir()
        create_snapshot(
            self.repo, ["guide.md", "context.md"], ["guide.md"], self.package / "source"
        )
        self.work = self.root / "candidate"
        shutil.copytree(self.repo, self.work)
        (self.work / "guide.md").write_text("reviewed replacement")
        self.store = self.root / "store"
        self.identifier = "1" * 32
        self.job = self.store / "jobs" / self.identifier
        self.job.mkdir(parents=True)
        export_candidate(self.package / "source", self.work, self.job / "artifact")
        atomic(
            self.job / "state.json",
            {"state": "completed", "cleanup_verified": True, "package_id": "2" * 64},
        )
        atomic(
            self.job / "review.json",
            {
                "decision": "accepted",
                "reviewer": "outer test reviewer",
                "notes": "data only",
                "verification": "static check",
                "job_id": self.identifier,
                "package_id": "2" * 64,
                "artifact_sha256": digest(
                    (self.job / "artifact/artifact.json").read_bytes()
                ),
            },
        )
        self.stub = patch.object(
            application, "verify_package", return_value=(self.package, {})
        )
        self.stub.start()
        self.addCleanup(self.stub.stop)

    def apply(self):
        return application.apply(self.identifier, self.repo, self.store)

    def stage(self, *, reviewed=False):
        with patch.object(staging, "verify_package", return_value=(self.package, {})):
            return staging.stage(
                self.identifier,
                self.root / "staged",
                reviewed=reviewed,
                store=self.store,
            )

    def seal_result(self):
        manifest = self.job / "artifact/artifact.json"
        atomic(
            self.job / "result.json",
            {
                "result": {
                    "artifact": {"manifest_sha256": digest(manifest.read_bytes())}
                }
            },
        )

    def test_stage_before_review_then_stage_outer_repair(self):
        self.seal_result()
        review = read(self.job / "review.json")
        (self.job / "review.json").unlink()
        original = self.stage()
        staged = Path(original["destination"])
        self.assertEqual(original["artifact"], "artifact")
        self.assertEqual((staged / "guide.md").read_text(), "reviewed replacement")
        self.assertEqual((staged / "context.md").read_text(), "context")
        with self.assertRaises(FileExistsError):
            self.stage()
        staged.rename(self.root / "first")
        (self.work / "guide.md").unlink()
        export_candidate(
            self.package / "source", self.work, self.job / "reviewed-artifact"
        )
        repair = self.job / "reviewed-artifact/artifact.json"
        atomic(
            self.job / "review.json",
            review
            | {
                "artifact": "reviewed-artifact",
                "artifact_sha256": digest(repair.read_bytes()),
                "decision": "accepted_with_repairs",
            },
        )
        reviewed = self.stage(reviewed=True)
        self.assertEqual(reviewed["artifact"], "reviewed-artifact")
        self.assertNotEqual(reviewed["artifact_sha256"], original["artifact_sha256"])
        self.assertFalse((staged / "guide.md").exists())
        self.assertEqual((self.repo / "guide.md").read_text(), "original")
        self.assertFalse((self.job / "application.json").exists())

    def test_stage_checks_seal_and_cleans_failed_materialization(self):
        self.seal_result()
        (self.job / "artifact/files/guide.md").write_text("changed")
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            self.stage()
        self.assertFalse((self.root / "staged").exists())
        with (self.job / "artifact/artifact.json").open("a") as out:
            out.write(" ")
        with self.assertRaisesRegex(ValueError, "manifest hash mismatch"):
            self.stage()

    def test_staging_requires_closed_job_and_separate_destination(self):
        with self.assertRaisesRegex(ValueError, "outside"):
            staging.stage(self.identifier, self.job / "extra", store=self.store)
        state = read(self.job / "state.json")
        atomic(self.job / "state.json", state | {"cleanup_verified": False})
        with self.assertRaisesRegex(ValueError, "cleanup"):
            self.stage()
        self.assertFalse((self.root / "staged").exists())

    def test_landing_facts_bind_original_review_application_and_frozen_recipe(self):
        self.seal_result()
        self.apply()
        state = read(self.job / "state.json")
        request = {"package_id": state["package_id"], "seed": 42}
        atomic(self.job / "request.json", request)
        snapshot_id = read(self.package / "source/snapshot.json")["snapshot_id"]
        atomic(
            self.job / "state.json",
            state
            | {
                "request_sha256": digest(encoded(request)),
                "snapshot_id": snapshot_id,
                "dispatch_seconds": 85,
            },
        )
        result = read(self.job / "result.json")["result"]
        atomic(
            self.job / "result.json",
            {
                "result": result
                | {
                    "worker_task_seconds": 72,
                    "clean_agent_completion": False,
                    "checks_passed": True,
                }
            },
        )
        config = self.package / "runtime/configs"
        config.mkdir(parents=True)
        atomic(config / "servers.json", {"test": {"artifact": {"files": []}}})
        registration = {
            "snapshot_id": snapshot_id,
            "recipe_source": {"task": "old-recipe"},
            "profile": "test",
            "task_seconds": 90,
        }
        with patch.object(
            landing, "verify_package", return_value=(self.package, registration)
        ):
            facts = landing.landing_facts(self.identifier, self.store)
            self.assertEqual(facts["recipe_task"], "old-recipe")
            self.assertTrue(facts["frozen_check_passed"])
            self.assertFalse(facts["clean_completion"])
            journal = read(self.job / "application.json")
            atomic(self.job / "application.json", journal | {"review_sha256": "stale"})
            with self.assertRaisesRegex(ValueError, "bound to this review"):
                landing.landing_facts(self.identifier, self.store)

    def test_applies_only_reviewed_path_and_records_receipt(self):
        result = self.apply()
        self.assertTrue(result["applied"])
        self.assertEqual((self.repo / "guide.md").read_text(), "reviewed replacement")
        self.assertEqual((self.repo / "context.md").read_text(), "context")
        self.assertEqual(result, read(self.job / "application.json"))
        with self.assertRaisesRegex(ValueError, "already started"):
            self.apply()

    def test_changed_readonly_dependency_blocks_application(self):
        (self.repo / "context.md").write_text("concurrent change")
        with self.assertRaisesRegex(ValueError, "Stale"):
            self.apply()
        self.assertEqual((self.repo / "guide.md").read_text(), "original")
        self.assertFalse((self.job / "application.json").exists())

    def test_modified_candidate_bytes_are_rejected(self):
        (self.job / "artifact/files/guide.md").write_text("not reviewed")
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            self.apply()
        self.assertEqual((self.repo / "guide.md").read_text(), "original")

    def test_review_cannot_authorize_another_package(self):
        r = read(self.job / "review.json")
        r["package_id"] = "3" * 64
        atomic(self.job / "review.json", r)
        with self.assertRaisesRegex(ValueError, "another job/package"):
            self.apply()

    def test_pending_review_cannot_apply(self):
        r = read(self.job / "review.json")
        r["decision"] = "pending"
        atomic(self.job / "review.json", r)
        with self.assertRaisesRegex(ValueError, "outer review required"):
            self.apply()

    def test_review_revocation_during_staging_blocks_application(self):
        def changed(*args):
            review = read(self.job / "review.json")
            review["decision"] = "rejected"
            atomic(self.job / "review.json", review)
            return self.package, {}

        with patch.object(application, "verify_package", side_effect=changed):
            with self.assertRaisesRegex(ValueError, "Review changed"):
                self.apply()
        self.assertEqual((self.repo / "guide.md").read_text(), "original")
        self.assertFalse((self.job / "application.json").exists())

    def test_mode_change_after_initial_preflight_blocks_application(self):
        original = application.check_application_base

        def changed(*args):
            result = original(*args)
            (self.repo / "guide.md").chmod(0o755)
            return result

        with patch.object(application, "check_application_base", side_effect=changed):
            with self.assertRaisesRegex(ValueError, "Base changed"):
                self.apply()
        self.assertEqual((self.repo / "guide.md").read_text(), "original")
        self.assertFalse(read(self.job / "application.json")["applied"])

    def test_review_cannot_be_rewritten_after_application_begins(self):
        review = read(self.job / "review.json")
        application.publish_review(self.identifier, review, self.store)
        self.apply()
        with self.assertRaisesRegex(ValueError, "journal exists"):
            application.publish_review(
                self.identifier, review | {"decision": "rejected"}, self.store
            )

    def test_symlink_live_target_does_not_overwrite_destination(self):
        other = self.root / "other"
        other.write_text("untouched")
        (self.repo / "guide.md").unlink()
        (self.repo / "guide.md").symlink_to(other)
        with self.assertRaises(OSError):
            self.apply()
        self.assertEqual(other.read_text(), "untouched")


if __name__ == "__main__":
    unittest.main()
