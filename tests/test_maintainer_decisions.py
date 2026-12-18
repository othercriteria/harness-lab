"""An adviser can inspect submitted work without seeing its eventual disposition."""

import json
import tempfile
import unittest
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

from harness_lab.delegation import stage
from harness_lab.delegation.artifacts import (
    create_snapshot,
    digest,
    export_candidate,
    load_snapshot,
)
from harness_lab.delegation.job import atomic, read

prepare = import_module("examples.maintainer-decisions.prepare")
check = import_module("examples.maintainer-decisions.check")


class DecisionTests(unittest.TestCase):
    def test_shape_is_bound_to_inputs_and_case(self):
        decision = dict(
            case="one",
            action="check",
            evidence=["candidate/a"],
            reason="?",
            next="probe",
        )

        def validate(data):
            return check.validate(data, "one", ["candidate/a", "assignment.md"])

        raw = json.dumps(decision).encode()
        self.assertEqual(validate(raw), decision)
        for delta in (
            dict(case="two"),
            dict(action="merge"),
            dict(reason="  "),
            dict(next="x" * 1200),
            dict(evidence=[]),
            dict(evidence=["candidate/a"] * 2),
            dict(evidence=["../review.json"]),
            dict(evidence=["/evaluation/check.py"]),
            dict(evidence=[{}]),
            dict(approved=True),
        ):
            with self.subTest(delta=delta), self.assertRaises(ValueError):
                validate(json.dumps(decision | delta).encode())
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            validate(b'{"action":"take",' + raw[1:])

    def test_only_original_submission_and_selected_evidence_cross_the_boundary(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store, runs, output = root / "store", root / "runs", root / "out"
            job_id, package_id = "1" * 32, "2" * 64
            job = store / "jobs" / job_id
            job.mkdir(parents=True)
            runs.mkdir()
            package = store / "packages" / package_id
            task = package / "runtime/tasks/delegated-task"
            (task / "public").mkdir(parents=True)
            (task / "public/task.md").write_text("Change the guide")
            (task / "private").mkdir()
            (task / "private/check.py").write_text("private check")
            source = root / "original"
            source.mkdir()
            (source / "guide").write_text("base")
            create_snapshot(source, ["guide"], ["guide"], package / "source")
            (source / "guide").write_text("submitted")
            export_candidate(package / "source", source, job / "artifact")
            (source / "guide").write_text("outer repair")
            export_candidate(package / "source", source, job / "reviewed-artifact")
            atomic(job / "review.json", {"decision": "accepted_with_repairs"})
            atomic(
                job / "state.json",
                dict(state="completed", cleanup_verified=True, package_id=package_id),
            )
            artifact = dict(
                manifest_sha256=digest((job / "artifact/artifact.json").read_bytes()),
                diff_sha256=digest((job / "artifact/changes.diff").read_bytes()),
            )
            result = dict(
                artifact=artifact,
                clean_agent_completion=False,
                checks_passed=None,
                trial="/ignored",
            )
            atomic(job / "result.json", dict(result=result))

            def make():
                with patch.object(stage, "verify_package", return_value=(package, {})):
                    return prepare.prepare(
                        job_id,
                        output,
                        case="one",
                        recipe="test",
                        reason="test",
                        store=store,
                        runs=runs,
                    )

            receipt = make()
            snapshot, files = load_snapshot(output / "source")
            self.assertEqual(snapshot["snapshot_id"], receipt["review_snapshot_id"])
            self.assertEqual(
                receipt["subject"]["artifact_sha256"], artifact["manifest_sha256"]
            )
            self.assertEqual(
                set(files),
                {"candidate/guide", "record.json", "assignment.md", "patch.diff"},
            )
            self.assertEqual(files["candidate/guide"], b"submitted")
            self.assertEqual(files["assignment.md"], b"Change the guide")
            self.assertEqual(
                json.loads(files["record.json"]),
                dict(
                    case="one",
                    changed_paths=["guide"],
                    clean_completion=False,
                    registered_checks_passed=None,
                    worker_handoff=None,
                ),
            )
            self.assertEqual(
                read(output / "spec.json")["allowed_write_paths"], ["decision.json"]
            )
            self.assertEqual(read(output / "packet.json")["inputs"], sorted(files))
            with self.assertRaises(FileExistsError):
                make()
            output = root / "second"
            trial = runs / ("delegate-" + job_id) / prepare.TRIAL_PATH
            trial.mkdir(parents=True)
            atomic(
                trial / "final-handoff.json",
                dict(handoff={"summary": "claim"}, private="hidden"),
            )
            self.assertNotEqual(make()["review_snapshot_id"], snapshot["snapshot_id"])
            self.assertEqual(
                read(output / "source/public/record.json")["worker_handoff"],
                {"summary": "claim"},
            )
            output = root / "damaged"
            (job / "artifact/changes.diff").write_text("modified")
            with self.assertRaisesRegex(ValueError, "diff hash"):
                make()
            self.assertFalse(output.exists())
