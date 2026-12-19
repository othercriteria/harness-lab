"""External verification from disposable fixtures and recorded transport outcomes."""

import json
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from harness_lab.verification import behavioral as grade
from harness_lab.runtime.control import UnsafeCleanup
from harness_lab.runtime.protocol import load_protocol, require_task_protocol
from harness_lab.task_graders import issue_selection
from harness_lab.verification.json_values import json_equal


class JsonComparisonTests(unittest.TestCase):
    def test_compares_json_types_and_rejects_unserializable_values(self):
        self.assertTrue(json_equal({"a": 1, "b": 2}, {"b": 2, "a": 1}))
        for actual, expected in (
            ({"value": True}, {"value": 1}),
            (1.0, 1),
            (float("nan"), float("nan")),
            (set(), set()),
        ):
            with self.subTest(actual=actual, expected=expected):
                self.assertFalse(json_equal(actual, expected))


class BehavioralGradeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "submitted"
        self.source.mkdir()
        self.output = self.root / "evidence"
        self.runtime = Mock(spec=["sandbox"])

    def gate(self):
        return grade.Gate(self.runtime, self.source, self.output)

    def verify_issues(self, transport):
        with patch.object(grade, "perform_tool", side_effect=transport):
            return grade.verify_behavior(
                self.runtime, self.source, "issue-selection", self.output
            )

    def test_event_ownership_revision_keeps_the_original_gate_and_fails_unobserved_cleanup(
        self,
    ):
        task = "event-import-guided-v13"
        limits = load_protocol("event-150-ownership-v2")
        require_task_protocol({"id": task}, limits)
        with self.assertRaises(ValueError):
            require_task_protocol({"id": "event-import-guided-v12"}, limits)
        revision = limits["behavioral_gate"]
        with self.assertRaises(ValueError):
            grade.verify_behavior(
                self.runtime,
                self.source,
                "event-import-guided-v12",
                self.output,
                revision=revision,
            )

        def original(gate):
            gate.record("original", True, {})

        def unobserved(gate, name, setup, command):
            # A clean transport alone must not count as an exercised close.
            observation = dict(
                connections=1,
                all_connections_closed=True,
                injected=False,
                constructor_returned=True,
                files=0,
                all_files_closed=True,
            )
            return grade.Probe(
                dict(returncode=0, stdout=json.dumps(observation), stderr=""),
                self.source,
            )

        with (
            patch("harness_lab.task_graders.event_import.check", original),
            patch.object(grade.Gate, "case", unobserved),
        ):
            old = grade.verify_behavior(self.runtime, self.source, task, self.output)
            new = grade.verify_behavior(
                self.runtime, self.source, task, self.root / "v2", revision=revision
            )
        self.assertTrue(old["passed"])
        self.assertEqual(
            [c["passed"] for c in new["checks"]], [True, True, False, False]
        )
        self.assertFalse(new["passed"])

    def test_versioned_sqlite_protocol_selects_only_its_registered_task(self):
        limits = load_protocol("sqlite-600-32k-ledger-case-v2")
        task = {"id": "sqlite-migrations-core-guided-v8"}
        self.assertEqual(limits["behavioral_gate"], "sqlite-ledger-case-v2")
        require_task_protocol(task, limits)
        with self.assertRaises(ValueError):
            require_task_protocol({"id": "sqlite-migrations-core-guided-v7"}, limits)

    def test_retired_ids_rejected_before_any_probe(self):
        for task in (
            "build-flow-engine",
            "build-flow-persistence",
            "event-import-guided-v11",
            "sqlite-migrations-core-guided-v7",
            "sqlite-migrations-v2",
        ):
            output = self.root / task
            with self.subTest(task=task), patch.object(grade, "perform_tool") as dispatch:
                with self.assertRaisesRegex(ValueError, "No external behavioral gate"):
                    grade.verify_behavior(self.runtime, self.source, task, output)
                dispatch.assert_not_called()
                self.assertFalse(output.exists())

    def test_ledger_extension_preserves_prior_checks_and_observes_both_plans(self):
        task = "sqlite-migrations-core-guided-v8"
        good = {"applied": [1], "pending": [], "target": 1}
        bad = {"applied": [], "pending": [1], "target": 1}

        def legacy(gate):
            gate.record("prior", True, {})

        with patch(
            "harness_lab.task_graders.sqlite_migrations.check",
            legacy,
        ):
            with patch.object(grade.Gate, "case") as run_probe:
                report = grade.verify_behavior(
                    self.runtime, self.source, task, self.output
                )
                self.assertTrue(report["passed"])
                run_probe.assert_not_called()
                for n, (second, code, expected) in enumerate(
                    ((good, 0, True), (bad, 0, False), (good, 1, False))
                ):
                    run_probe.return_value = grade.Probe(
                        {
                            "returncode": code,
                            "stderr": "",
                            "stdout": json.dumps(
                                {"schema_migrations": good, "SCHEMA_MIGRATIONS": second}
                            ),
                        },
                        self.source,
                    )
                    report = grade.verify_behavior(
                        self.runtime,
                        self.source,
                        task,
                        self.root / str(n),
                        revision="sqlite-ledger-case-v2",
                    )
                    self.assertEqual(report["passed"], expected)
                    self.assertEqual(
                        [(c["name"], c["passed"]) for c in report["checks"]],
                        [
                            ("prior", True),
                            ("migration_ledger_case_equivalence", expected),
                        ],
                    )
                    self.assertEqual(report["behavioral_gate"], "sqlite-ledger-case-v2")

    def test_fresh_cases_replace_fixture_roots_and_steps_use_returned_workspace(self):
        (self.source / "probe").mkdir()
        (self.source / "probe/stale").write_text("left by submission")

        def transition(runtime, workspace, name, arguments, timeout, prefix):
            self.assertIs(runtime, self.runtime)
            self.assertFalse((workspace / "probe/stale").exists())
            if arguments["command"] == "continue":
                self.assertEqual((workspace / "probe/product").read_bytes(), b"old")
            updated = workspace.with_name("0001")
            shutil.copytree(workspace, updated)
            (updated / "probe/product").write_bytes(
                (workspace / "probe/input").read_bytes()
            )
            prefix.with_suffix(".cleanup.json").write_text('{"verified":true}')
            return {"ok": True}, updated

        gate = self.gate()
        with patch.object(grade, "perform_tool", transition):
            first = gate.case("first", {"probe/input": b"old"}, "produce")
            second = gate.step(first, "continue", {"probe/input": b"new"})
        self.assertEqual(gate.read(first, "probe/product"), b"old")
        self.assertEqual(gate.read(second, "probe/product"), b"new")
        self.assertTrue((self.source / "probe/stale").is_file())
        self.assertFalse((self.source / "probe/input").exists())
        self.assertEqual(gate.finish()["sandbox_calls"], 2)
        self.assertTrue(gate.absent(first, "probe/absent"))

    def test_sqlite_observer_receives_only_data_and_available_sidecars(self):
        for name in ("result.db", "result.db-wal", "unrelated.py"):
            (self.source / name).write_bytes(name.encode())
        gate = self.gate()

        def observe(workspace, spec, prefix):
            self.assertEqual(
                {p.name: p.read_bytes() for p in workspace.iterdir()},
                {"database": b"result.db", "database-wal": b"result.db-wal"},
            )
            self.assertEqual(spec["mode"], "grade")
            self.assertEqual(spec["argv"][:4], ["/bin/python3", "-I", "-S", "-c"])
            prefix.with_suffix(".cleanup.json").write_text('{"verified":true}')
            return {"ok": True, "stdout": "[[[7]]]", "stderr": ""}, None

        self.runtime.sandbox.side_effect = observe
        rows = gate.observe_sqlite(
            grade.Probe({}, self.source), "result.db", ["SELECT 7"]
        )
        self.assertEqual(rows, [[[7]]])
        self.assertEqual(gate.finish()["sandbox_calls"], 1)

    def test_pagination_grades_matching_stdout_only_on_clean_success(self):
        stdout = json.dumps({"construction_lazy": [[], []]})
        for name, result, actual, passed in (
            ("clean", {"stdout": stdout, "stderr": "", "ok": True}, [[], []], True),
            ("failed", {"stdout": stdout, "stderr": "", "ok": False}, [[], []], False),
            ("stderr", {"stdout": stdout, "stderr": "warn", "ok": True}, [[], []], False),
            ("malformed", {"stdout": "[", "stderr": "", "ok": True}, None, False),
            ("nonmapping", {"stdout": "[]", "stderr": "", "ok": True}, None, False),
        ):
            with self.subTest(name=name), patch.object(
                grade.Gate, "case", return_value=grade.Probe(result, self.source)
            ):
                report = grade.verify_behavior(
                    self.runtime, self.source, "pagination", self.root / name
                )
                first, *others = report["checks"]
                self.assertEqual(first["name"], "construction_lazy")
                self.assertIs(first["passed"], passed)
                self.assertEqual(first["details"], {"expected": [[], []], "actual": actual})
                self.assertFalse(any(check["passed"] for check in others))

    def test_empty_and_mixed_check_summaries(self):
        gate = self.gate()
        self.assertFalse(gate.finish()["passed"])
        gate = grade.Gate(self.runtime, self.source, self.root / "mixed")
        gate.record("first", True, {"exit": 0})
        gate.record("second", False, {"exit": 1})
        summary = gate.finish()
        self.assertFalse(summary["passed"])
        self.assertEqual(
            summary, json.loads((gate.output / "summary.json").read_bytes())
        )
        for index, check in enumerate(summary["checks"]):
            self.assertEqual(
                check,
                json.loads((gate.output / f"check-{index:03d}.json").read_bytes()),
            )

    def test_rejected_setup_does_not_count_as_a_sandbox_dispatch(self):
        gate = self.gate()
        with patch.object(grade, "perform_tool") as dispatch:
            with self.assertRaisesRegex(ValueError, "namespace"):
                gate.case("invalid", {"unexpected/file": b"input"}, "unused")
            dispatch.assert_not_called()
        self.assertEqual(gate.finish()["sandbox_calls"], 0)

    def test_candidate_and_observer_share_one_call_budget(self):
        gate = self.gate()
        (self.source / "test.db").write_bytes(b"fixture")

        def command(runtime, workspace, name, arguments, timeout, prefix):
            prefix.with_suffix(".cleanup.json").write_text('{"verified":true}')
            return {"ok": True}, workspace

        def observe(workspace, spec, prefix):
            prefix.with_suffix(".cleanup.json").write_text('{"verified":true}')
            return {"ok": True, "stdout": "[]", "stderr": ""}, None

        self.runtime.sandbox.side_effect = observe
        with patch.object(grade, "perform_tool", side_effect=command) as dispatch:
            for _ in range(31):
                probe = gate.case("ordinary", {}, "command")
            self.assertEqual(gate.observe_sqlite(probe, "test.db", ["SELECT 1"]), [])
            with self.assertRaisesRegex(RuntimeError, "limit"):
                gate.step(probe, "over budget")
            with self.assertRaisesRegex(RuntimeError, "limit"):
                gate.observe_sqlite(probe, "test.db", [])
            self.assertEqual(dispatch.call_count, 31)
        self.runtime.sandbox.assert_called_once()
        self.assertEqual(gate.finish()["sandbox_calls"], 32)

    def test_nonfatal_transport_error_requires_verified_cleanup(self):
        def failure(runtime, workspace, name, arguments, timeout, prefix):
            prefix.with_suffix(".cleanup.json").write_text('{"verified":true}')
            raise RuntimeError("transport unavailable")

        result = self.verify_issues(failure)
        self.assertFalse(result["passed"])
        self.assertEqual(
            result["checks"],
            [
                {
                    "name": "gate-error",
                    "passed": False,
                    "details": {
                        "type": "RuntimeError",
                        "message": "transport unavailable",
                    },
                }
            ],
        )

    def test_missing_or_malformed_cleanup_aborts_even_after_a_normal_return(self):
        for index, content in enumerate((None, "{", '{"verified":1}')):
            with self.subTest(content=content):
                self.output = self.root / str(index)

                def command(runtime, workspace, name, arguments, timeout, prefix):
                    if content is not None:
                        prefix.with_suffix(".cleanup.json").write_text(content)
                    return {"ok": True}, workspace

                with self.assertRaises(UnsafeCleanup):
                    self.verify_issues(command)
                result = json.loads((self.output / "summary.json").read_bytes())
                self.assertFalse(result["passed"])
                self.assertEqual(result["checks"][-1]["name"], "unsafe-cleanup")

    def test_cleanup_failure_survives_failure_to_write_audit(self):
        write = grade.write_json
        for filename in ("check-000.json", "summary.json"):
            with self.subTest(filename=filename):
                self.output = self.root / filename
                original = UnsafeCleanup("unverified sandbox cleanup")

                def fail_one_write(path, value):
                    if path.name == filename:
                        raise OSError("storage full")
                    write(path, value)

                with (
                    patch.object(grade, "write_json", fail_one_write),
                    self.assertRaises(UnsafeCleanup) as raised,
                ):
                    self.verify_issues(original)
                self.assertIs(raised.exception, original)
                self.assertIn("storage full", " ".join(original.__notes__))

    def test_issue_rejection_requires_a_completed_program_exit(self):
        # Model the observable CLI effects for each case. No candidate runs in this test.
        def exporter(runtime, workspace, name, arguments, timeout, prefix):
            calls = workspace / "probe/calls"
            argv = shlex.split(arguments["command"])
            issues = [arg for flag, arg in zip(argv, argv[1:]) if flag == "--issue"]
            status, stop = 2, None
            if issues == ["09", "12", "9"]:
                status = 0
                numbers = [9, 12]
                calls.write_text(
                    "".join(
                        json.dumps(["issue", "view", str(n)]) + "\n" for n in numbers
                    )
                )
                rows = [
                    {"number": n, "labels": ["a", "z"], "state": "CLOSED"}
                    for n in numbers
                ]
                (workspace / "probe/out").write_text(json.dumps({"issues": rows}))
            elif issues == ["5", "113"]:
                calls.write_text('["issue","view","5"]\n["issue","view","113"]\n')
            elif issues == ["3", "00"]:
                stop = "tool_wall_limit"
            elif issues == ["７"]:
                status = -15
            prefix.with_suffix(".cleanup.json").write_text('{"verified":true}')
            return {
                "ok": status == 0,
                "returncode": status,
                "stopped_by": stop,
            }, workspace

        report = self.verify_issues(exporter)
        checks = {row["name"]: row["passed"] for row in report["checks"]}
        self.assertEqual(
            checks,
            {
                "selected": True,
                "missing": True,
                "zero": False,
                "unicode": False,
                "too-many": True,
            },
        )
        self.assertFalse(report["passed"])

    def test_issue_lookup_fixture_identifies_the_requested_issue(self):
        # This runs the outer grader's trusted gh stand-in.
        probe = self.root / "probe"
        probe.mkdir()
        fake = probe / "gh"
        fake.write_bytes(issue_selection.FAKE)
        fields = "number,state,title,body,url,updatedAt,labels"
        for number in (9, 12):
            raw = subprocess.check_output(
                [
                    sys.executable,
                    "-I",
                    "-S",
                    str(fake),
                    "issue",
                    "view",
                    str(number),
                    "--repo",
                    "example/repo",
                    "--json",
                    fields,
                ],
                cwd=self.root,
            )
            issue = json.loads(raw)
            self.assertEqual(issue["number"], number)
            self.assertEqual(
                issue["url"], f"https://github.com/example/repo/issues/{number}"
            )
