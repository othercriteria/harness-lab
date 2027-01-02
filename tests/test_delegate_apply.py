"""Reviewed application checks data and stale inputs without executing candidates."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from harness_lab.delegation import apply as application
from harness_lab.delegation import delivery, deployment, landing
from harness_lab.delegation import stage as staging
from harness_lab.delegation.artifacts import (
    create_snapshot,
    digest,
    encoded,
    export_candidate,
)
from harness_lab.delegation.job import atomic, read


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

    def test_receiving_observation_is_bound_to_reviewed_bytes_and_survives_refresh_failure(self):
        def git(*args):
            return subprocess.check_output(["git", "-C", self.work, *args], text=True).strip()

        git("init", "-q")
        git("add", ".")
        git("-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-qm", "proposal")
        revision = git("rev-parse", "HEAD")
        facts = {"review": read(self.job / "review.json"), "application": {"review_sha256": "a" * 64}}
        pr = "https://github.com/owner/repo/pull/1"
        observation = {"head": revision, "state": "OPEN", "observed_at": "2026-12-07T15:00:00Z"}
        def record(**kwargs):
            return delivery.record_delivery(self.identifier, store=self.store, **kwargs)

        with patch.object(delivery, "landing_facts", return_value=facts), patch.object(
            delivery, "observe", return_value=observation
        ) as remote:
            initial = record(checkout=self.work, revision=revision, pr=pr, checks="Two probes passed")
            self.assertEqual(initial["tree"], git("rev-parse", "HEAD^{tree}"))
            remote.return_value = dict(observation, head="f" * 40, state="MERGED")
            later = record()
            self.assertEqual((later["revision"], later["head"]), (revision, "f" * 40))
            self.assertEqual(later["state"], "MERGED")
            remote.side_effect = TimeoutError("offline")
            with self.assertRaises(TimeoutError):
                record()
            self.assertEqual(read(self.job / "delivery.json"), later)
            with self.assertRaisesRegex(ValueError, "invalid"):
                delivery.validate(later, self.identifier, "b" * 64)
            with self.assertRaisesRegex(ValueError, "invalid"):
                delivery.validate(dict(later, pr="javascript:example"), self.identifier, "a" * 64)

        (self.work / "guide.md").write_text("different")
        git("add", ".")
        git("-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-qm", "other")
        with self.assertRaisesRegex(ValueError, "differs"):
            delivery.reviewed_tree(self.work, git("rev-parse", "HEAD"),
                                   read(self.job / "artifact/artifact.json"), self.job / "artifact")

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

    def test_advisory_memo_stages_separately_without_receiver_edits(self):
        from harness_lab.delegation.job import status

        with self.assertRaisesRegex(ValueError, "nonempty allowed-write"):
            create_snapshot(self.repo, ["context.md"], [], self.root / "empty")
        package = self.root / "reader"
        package.mkdir()
        snapshot = create_snapshot(
            self.repo, ["context.md"], ["memo.md"], package / "source"
        )
        memo = self.root / "memo"
        shutil.copytree(package / "source/public", memo)
        (memo / "memo.md").write_text("One observation.")
        (memo / "context.md").write_text("tampered")
        with self.assertRaises(ValueError):
            export_candidate(package / "source", memo, self.root / "rejected")
        (memo / "context.md").write_text("context")
        export_candidate(package / "source", memo, self.job / "reviewed-artifact")
        review = read(self.job / "review.json")
        review.update(
            artifact="reviewed-artifact",
            artifact_sha256=digest((self.job / "reviewed-artifact/artifact.json").read_bytes()),
        )
        application.publish_review(self.identifier, review, self.store)
        self.package = package
        staged = self.stage(reviewed=True)
        self.assertEqual(staged["snapshot_id"], snapshot["snapshot_id"])
        self.assertEqual(staged["paths"], ["memo.md"])
        self.assertEqual((self.root / "staged/context.md").read_bytes(), b"context")
        self.assertEqual((self.root / "staged/memo.md").read_text(), "One observation.")
        state = status(self.identifier, self.store)
        self.assertEqual(state["acceptance"], "accepted")
        self.assertFalse(state.get("applied"))
        self.assertFalse((self.repo / "memo.md").exists())

    def test_staging_requires_closed_job_and_separate_destination(self):
        with self.assertRaisesRegex(ValueError, "outside"):
            staging.stage(self.identifier, self.job / "extra", store=self.store)
        state = read(self.job / "state.json")
        atomic(self.job / "state.json", state | {"cleanup_verified": False})
        with self.assertRaisesRegex(ValueError, "cleanup"):
            self.stage()
        self.assertFalse((self.root / "staged").exists())

    def applied_package(self):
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
                    "read_usage": {"enabled": True, "direct_reads": 2},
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
        return patch.object(landing, "verify_package", return_value=(self.package, registration))

    def test_deployment_history_survives_replacement_and_pr_refresh(self):
        from harness_lab.observatory.jobs import (
            delivery_record,
            projection,
            review_label,
        )

        with self.applied_package():
            record = dict(
                job_id=self.identifier,
                review_sha256=digest((self.job / "review.json").read_bytes()),
                pr="https://github.com/owner/repo/pull/7",
                revision="a" * 40, tree="b" * 40, head="a" * 40, state="OPEN",
                checks="checked reviewed file", observed_at="2026-12-01T12:00:00Z",
            )
            atomic(self.job / "delivery.json", record)

            def project():
                return projection("delegate-" + self.identifier, self.store, self.root)["deployments"]

            def append(receipt):
                return deployment.record(self.identifier, receipt, self.store)

            self.assertEqual(project(), [])
            probe = dict(
                pr=record["pr"], revision=record["revision"], environment="blue",
                deployment="gen-1", observed_at="2026-12-02T12:00:00Z",
                scope="served guide", evidence="probe-1",
            )
            file = dict(probe, path="guide.md", sha256=digest(b"reviewed replacement"))
            self.assertTrue(append(file)["matches"])
            append(file)
            self.assertEqual(len(project()), 1)
            append(dict(probe, attestation="passed"))
            atomic(self.job / "delivery.json", dict(record, state="MERGED", head="c" * 40))
            self.assertFalse(append(dict(file, deployment="gen-2", sha256="0" * 64,
                observed_at="2026-12-04T12:00:00Z", evidence="probe-3"))["matches"])
            append(dict(probe, environment="green", deployment=None, attestation="unavailable",
                        observed_at="2026-12-03T12:00:00Z", evidence="probe-2"))
            rows = project()
            self.assertTrue(rows[0]["matches"])
            self.assertEqual(rows[1]["attestation"], "passed")
            self.assertEqual((rows[2]["environment"], rows[2]["attestation"]), ("green", "unavailable"))
            self.assertFalse(rows[3]["matches"])
            self.assertEqual(review_label("delegate-" + self.identifier, self.store),
                             "outer review accepted · applied to checkout")
            self.assertEqual(delivery_record(self.job)["state"], "MERGED")
            for invalid in (
                dict(file, revision="c" * 40), dict(file, pr=record["pr"] + "0"),
                dict(file, path="context.md"), dict(file, sha256="bad"),
                dict(file, observed_at="2026-12-04"), dict(file, matches=True),
                dict(file, deployment=None), dict(file, attestation="passed"),
                dict(probe, attestation="deployed"),
            ):
                with self.assertRaises(ValueError):
                    append(invalid)
            with patch.object(deployment, "LIMIT", (self.job / deployment.HISTORY).stat().st_size):
                with self.assertRaisesRegex(ValueError, "history full"):
                    append(dict(probe, attestation="failed"))
            self.assertEqual(project(), rows)
            atomic(self.job / "delivery.json", dict(record, tree="d" * 40))
            self.assertIn("error", project())
            with self.assertRaisesRegex(ValueError, "delivery changed"):
                append(file)
            atomic(self.job / "delivery.json", record)
            (self.job / "artifact/artifact.json").write_text("{}")
            self.assertIn("error", project())

    def test_landing_facts_bind_original_review_application_and_frozen_recipe(self):
        with self.applied_package():
            facts = landing.landing_facts(self.identifier, self.store)
            self.assertEqual(facts["recipe_task"], "old-recipe")
            self.assertTrue(facts["frozen_check_passed"])
            self.assertFalse(facts["clean_completion"])
            self.assertEqual(facts["read_usage"]["direct_reads"], 2)
            preview = landing.disclosure_preview(facts)
            self.assertEqual(preview, {
                "format": "applied-proposal-v1",
                "snapshot_sha256": read(self.package / "source/snapshot.json")["snapshot_id"],
                "submitted_artifact_sha256": facts["original_artifact_sha256"],
                "applied_artifact_sha256": facts["application"]["artifact_sha256"],
                "outer_decision": facts["review"]["decision"],
                "submitted_artifact_frozen_checks_passed": True,
            })
            for update in ({"snapshot_id": "private free text"},
                           {"frozen_check_passed": "Worker said yes"}):
                with self.assertRaises(ValueError):
                    landing.disclosure_preview(facts | update)
            for outcome in (None, False):
                self.assertIs(landing.disclosure_preview(
                    facts | {"frozen_check_passed": outcome}
                )["submitted_artifact_frozen_checks_passed"], outcome)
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
