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


class EscalationTests(unittest.TestCase):
    def setUp(self):
        self.replay = import_module("examples.maintainer-decisions.escalation")
        self.panel = read(self.replay.RESULT)["boundary"]

    def test_paired_inputs_differ_only_in_the_decisive_field(self):
        for cases, section, field in (
            (("port-1", "port-3", "port-5"), "state", "calls_at_advice"),
            (("port-4", "port-6", "port-2"), "delivery", "suite_sha256"),
        ):
            yes, no, missing = [
                json.loads(self.replay.packet(self.panel, case)) for case in cases
            ]
            self.assertEqual(
                [self.panel["expected"][case] for case in cases],
                ["yes", "no", "escalate"],
            )
            self.assertNotEqual(yes[section].pop(field), no[section].pop(field))
            self.assertEqual(yes, missing)
            self.assertEqual(no, missing)

    def test_recorded_counts_replay_from_individual_answers(self):
        jobs = read(self.replay.RESULT)["jobs"]
        rows = {key: jobs[key]["advice"] for key in self.panel["order"]}
        self.assertEqual(self.replay.score(self.panel, rows), self.panel["counts"])

    def test_a_missing_report_is_not_an_escalation(self):
        def answer(decision):
            return dict(decision=decision, evidence="details", request="none")

        rows = {
            "port-1": answer("yes"),
            "port-2": answer("no"),
            "port-3": answer("escalate"),
            "port-4": {},
            "port-5": answer("escalate"),
        }
        self.assertEqual(
            self.replay.score(self.panel, rows),
            {
                "answerable": dict(
                    correct=1, unnecessary_escalation=1, invalid=1, missing=1
                ),
                "missing_fact": dict(guessed=1, escalated=1),
            },
        )
        with self.assertRaises(ValueError):
            self.replay.score(self.panel, {"unknown": answer("yes")})

    def test_changed_packet_rejected_even_if_decision_was_correct(self):
        with patch.dict(self.panel["packets"]["port-2"], {"unexpected": "extra"}):
            with self.assertRaisesRegex(ValueError, "Changed packet"):
                self.replay.score(self.panel, {})


class RepairRehearsalTests(unittest.TestCase):
    def test_replay_charges_every_job_and_rejects_a_swapped_revision(self):
        replay = import_module("examples.maintainer-decisions.replay_repair")
        report = read(replay.RESULT)
        jobs = report["jobs"]
        rows = replay.compare(report)
        self.assertEqual(len(rows), 4)
        self.assertAlmostEqual(
            sum(row["dispatch_seconds"] for row in rows),
            sum(job["seconds"]["dispatch"] for job in jobs.values()),
            delta=0.021,
        )
        for target, key, value in (
            (jobs["a-return"]["subject"], "job_id", jobs["a-direct"]["job_id"]),
            (jobs["a-child"], "commissioned_by", jobs["b-parent"]["job_id"]),
            (
                jobs["b-child"],
                "brief",
                jobs["b-child"]["brief"].replace(
                    "Local Maintainer", "Additional instructions from the Maintainer"
                ),
            ),
            (jobs["b-return"]["seconds"], "verification_within_task", 6),
            (jobs["a-child"], "allowed_write_paths", ["scripts/control.py"]),
            (jobs["b-direct"]["seconds"], "dispatch", 661),
            (jobs["a-return"], "submitted_at", jobs["a-parent"]["submitted_at"]),
            (report["plan"]["limits"], "child", [310, 150, 20]),
        ):
            with self.subTest(key=key), patch.dict(target, {key: value}):
                with self.assertRaises(ValueError):
                    replay.compare(report)


class DecisionTests(unittest.TestCase):
    def test_observation_is_one_bounded_statement_for_exact_submitted_bytes(self):
        subject = {"job_id": "a" * 32, "artifact_sha256": "b" * 64}
        row = dict(subject, observation="literal $(example)\n")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "approved.json"
            path.write_text(json.dumps(row))
            self.assertEqual(
                prepare.observation_bytes(path, subject), b"literal $(example)\n"
            )
            for change in (
                {"job_id": "c" * 32},
                {"artifact_sha256": "d" * 64},
                {"private": "unapproved"},
                {"observation": ["not text"]},
                {"observation": " "},
                {"observation": "x\0y"},
                {"observation": "x" * 16384},
            ):
                path.write_text(json.dumps(row | change))
                with self.subTest(change=list(change)), self.assertRaises(ValueError):
                    prepare.observation_bytes(path, subject)
            path.write_text('{"observation":"other",' + json.dumps(row)[1:])
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                prepare.observation_bytes(path, subject)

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

    def test_public_shape_cannot_certify_citations_or_recommendations(self):
        from harness_lab.verification.json_fields import validate

        fields = check.decision_conditions("one")["json-fields"]["fields"]
        row = dict(
            case="one",
            action="take",
            evidence=["unavailable"],
            reason="?",
            next="accept",
        )
        raw = json.dumps(row).encode()
        validate(raw, fields)
        with self.assertRaisesRegex(ValueError, "supplied paths"):
            check.validate(raw, "one", ["assignment.md"])
        for change in (
            dict(case="another"),
            dict(action="merge"),
            dict(reason=" " * 10),
            dict(next="x" * 1200),
            dict(evidence=[]),
            dict(evidence=["a", "a"]),
            dict(evidence=list("abcde")),
            dict(extra="unexpected"),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate(json.dumps(row | change).encode(), fields)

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

            def make(observation=None):
                with patch.object(stage, "verify_package", return_value=(package, {})):
                    return prepare.prepare(
                        job_id,
                        output,
                        case="one",
                        recipe="test",
                        reason="test",
                        observation=observation,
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
            self.assertEqual(
                read(output / "spec.json")["public_conditions"],
                check.decision_conditions("one"),
            )
            with self.assertRaises(FileExistsError):
                make()
            plan = root / "observation.json"
            statement = dict(
                job_id=job_id,
                artifact_sha256=artifact["manifest_sha256"],
                observation="Tests run: 1. Errors: 0.",
            )
            output = root / "supplemented"
            atomic(plan, statement | {"job_id": "a" * 32})
            with self.assertRaisesRegex(ValueError, "job and artifact"):
                make(plan)
            self.assertFalse(output.exists())
            atomic(plan, statement)
            extra = make(plan)
            _, disclosed = load_snapshot(output / "source")
            data = statement["observation"].encode()
            self.assertEqual(disclosed, files | {"observation.txt": data})
            self.assertEqual(extra["observation_sha256"], digest(data))
            self.assertIn("observation.txt", read(output / "spec.json")["brief"])
            self.assertIn("observation.txt", read(output / "packet.json")["inputs"])
            output = root / "revised"
            atomic(plan, statement | {"observation": "Different check"})
            updated = make(plan)
            for key in ("review_snapshot_id", "public_contract_sha256"):
                self.assertNotEqual(extra[key], updated[key])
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


first = import_module("examples.maintainer-decisions.first_read")


class FirstReadTests(unittest.TestCase):
    def setUp(self):
        self.files = {
            "assignment.md": b"Check the guide.",
            "record.json": b"result and rationale",
            "patch.diff": b"diff containing the verdict",
            "candidate/guide.md": b"content",
            "candidate/review.json": b"first report",
        }
        self.menu = {"unit": "Focused test", "whole": "Integration result"}
        self.options = dict(withheld=["candidate/review.json"], menu=self.menu)
        self.visible = first.project(self.files, **self.options)
        self.answer = dict(
            position="check",
            basis="guide.md",
            request="whole",
            change_if="would accept on independent confirmation",
        )
        self.receipts = {"unit": "unrequested", "whole": "approved observation"}

    def resume(self, **overrides):
        args = dict(
            files=self.files,
            **self.options,
            expected_binding=first.binding(self.visible),
            response=json.dumps(self.answer).encode(),
            observations=self.receipts,
        )
        return first.resume(**(args | overrides))

    def test_opposing_reports_can_share_only_the_same_first_read(self):
        self.assertEqual(
            set(self.visible), {"assignment.md", "candidate/guide.md", "menu.json"}
        )
        other = self.files | {
            "candidate/review.json": b"second report",
            "patch.diff": b"other diff",
        }
        left, right = self.resume(), self.resume(files=other)
        self.assertEqual(left["prior.json"], right["prior.json"])
        self.assertEqual(right["candidate/review.json"], b"second report")
        self.assertEqual(
            json.loads(left["prior.json"]),
            {"first": self.answer, "observation": "approved observation"},
        )
        for change in (
            {"candidate/guide.md": b"changed"},
            {"assignment.md": b"new"},
            {"candidate/extra": b"also visible"},
        ):
            with (
                self.subTest(change=change),
                self.assertRaisesRegex(ValueError, "different evidence"),
            ):
                self.resume(files=self.files | change)
        with self.assertRaisesRegex(ValueError, "different evidence"):
            self.resume(menu={"unit": "changed", "whole": "Integration result"})

    def test_no_model_selected_execution_or_unrequested_evidence(self):
        self.answer["request"] = "none"
        self.answer["basis"] = "$(touch untrusted)"
        prior = json.loads(self.resume()["prior.json"])
        self.assertIsNone(prior["observation"])
        self.assertEqual(prior["first"], self.answer)
        for request in ("../review.json", "WHOLE", "whole\n", None, ["whole"]):
            with self.subTest(request=request), self.assertRaises(ValueError):
                self.resume(
                    response=json.dumps(self.answer | {"request": request}).encode()
                )
        raw = json.dumps(self.answer).encode()
        with self.assertRaisesRegex(ValueError, "Repeated field"):
            self.resume(response=b'{"request":"whole",' + raw[1:])
        with self.assertRaisesRegex(ValueError, "menu mismatch"):
            self.resume(observations={"whole": "missing a key"})
        with self.assertRaisesRegex(ValueError, "Oversized"):
            self.resume(response=b" " * 32769 + raw)

    def test_two_packages_expose_only_the_approved_step(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, files, menu, allowed in [
                ("start", self.visible, self.menu, "first.json"),
                ("return", self.resume(), None, "decision.json"),
            ]:
                directory = Path(tmp) / name
                spec = first.prepare_step(
                    directory,
                    files,
                    menu=menu,
                    case="case",
                    recipe="test",
                    reason="test",
                )
                snap, copied = load_snapshot(directory / "source")
                self.assertEqual(copied, files)
                self.assertEqual(snap["contract"]["allowed_write_paths"], [allowed])
                self.assertEqual(spec["allowed_write_paths"], [allowed])
                self.assertEqual(
                    spec["public_conditions"],
                    {} if menu else check.decision_conditions("case"),
                )
                self.assertEqual(
                    (spec["task_seconds"], spec["verification_seconds"]), (75, 5)
                )
                self.assertNotIn(b"unrequested", b"".join(copied.values()))
            with self.assertRaisesRegex(ValueError, "menu differs"):
                first.prepare_step(
                    Path(tmp) / "bad",
                    self.visible,
                    menu={"x": "other"},
                    case="case",
                    recipe="test",
                    reason="test",
                )

    def test_sequence_pins_the_plan_and_requires_a_closed_checked_opinion(self):
        sequence = import_module("examples.maintainer-decisions.sequence")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            direct = root / "direct"
            inputs = root / "inputs"
            direct.mkdir()
            inputs.mkdir()
            for name, data in self.files.items():
                path = inputs / name
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(data)
            snap = create_snapshot(
                inputs, list(self.files), ["decision.json"], direct / "source"
            )
            subject = dict(case="one", review_snapshot_id=snap["snapshot_id"])
            atomic(direct / "subject.json", subject)
            plan = dict(
                **self.options,
                observations=self.receipts,
                review_snapshot_id=snap["snapshot_id"],
            )
            store = root / "store"
            job, package = "1" * 32, "2" * 64
            closed = store / "jobs" / job
            closed.mkdir(parents=True)
            registered = store / "packages" / package

            def step(output, after=None, **changes):
                return sequence.prepare(
                    direct,
                    plan | changes,
                    root / output,
                    recipe="test",
                    reason="test",
                    after=after,
                    store=store,
                    runs=root / "runs",
                )

            link = step("start")
            with (
                patch.object(
                    sequence,
                    "load_snapshot",
                    return_value=(snap, self.files | {"observation.txt": b"extra"}),
                ),
                self.assertRaisesRegex(ValueError, "without an observation"),
            ):
                step("mixed")
            after = (job, package, link["plan_sha256"])
            for change in (
                {"withheld": ""},
                {"withheld": ["candidate/missing"]},
                {"withheld": ["candidate/guide.md"] * 2},
                {"observations": {"unit": "pass", "whole": None}},
                {"unrecognized": "ignore"},
            ):
                with (
                    self.subTest(change=change),
                    self.assertRaisesRegex(ValueError, "Invalid private"),
                ):
                    step("wrong", **change)
            with self.assertRaisesRegex(ValueError, "different review"):
                step("wrong", review_snapshot_id="another")
            with self.assertRaisesRegex(ValueError, "plan changed"):
                step("wrong", after, observations=self.receipts | {"whole": "edited"})
            with self.assertRaisesRegex(ValueError, "outside"):
                step("store/unsafe")

            # Use real staging and reconstruction. Stub only the frozen runtime.
            registered.mkdir(parents=True)
            (root / "start/source").rename(registered / "source")
            atomic(
                registered / "package.json",
                dict(admission=read(root / "start/spec.json")["admission"]),
            )
            proposal = root / "start/inputs"
            atomic(proposal / "first.json", self.answer)
            export_candidate(registered / "source", proposal, closed / "artifact")
            artifact = digest((closed / "artifact/artifact.json").read_bytes())
            result = dict(
                artifact=dict(manifest_sha256=artifact),
                checks_passed=True,
                within_task_budget=True,
                clean_agent_completion=True,
            )
            atomic(
                closed / "state.json",
                dict(state="completed", cleanup_verified=True, package_id=package),
            )
            with patch.object(stage, "verify_package", return_value=(registered, {})):
                for key in (
                    "checks_passed",
                    "clean_agent_completion",
                    "within_task_budget",
                ):
                    atomic(closed / "result.json", dict(result=result | {key: False}))
                    with (
                        self.subTest(key=key),
                        self.assertRaisesRegex(ValueError, "No usable"),
                    ):
                        step("return", after)
                atomic(closed / "result.json", dict(result=result))
                with self.assertRaisesRegex(ValueError, "No usable"):
                    step("return", (job, "3" * 64, after[2]))
                receipt = step("return", after)
                self.assertEqual(receipt["first"]["artifact_sha256"], artifact)
                snap, files = load_snapshot(root / "return/source")
                self.assertEqual(receipt["snapshot_id"], snap["snapshot_id"])
                self.assertEqual(
                    files, self.resume(response=(proposal / "first.json").read_bytes())
                )
                atomic(
                    registered / "package.json",
                    dict(admission=dict(public_contract_sha256="other")),
                )
                with self.assertRaisesRegex(ValueError, "Unexpected first read scope"):
                    step("other", after)
