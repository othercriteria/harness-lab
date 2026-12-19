"""Offline replay of receiver facts, independent of the adviser's conclusion."""

import json
import tempfile
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from importlib import import_module
from io import StringIO
from pathlib import Path

from harness_lab.tools.static_review import check_write
from harness_lab.verification.json_fields import check

refs = import_module("examples.maintainer-decisions.references")


class ReferenceTests(unittest.TestCase):
    def setUp(self):
        self.static = json.loads(refs.STATIC.read_bytes())
        self.earlier = json.loads(refs.EARLIER.read_bytes())
        self.cases = refs.panel(self.earlier, self.static)

    def test_original_projection_absence_and_mismatch_are_distinct(self):
        complete = self.cases["split-2"]["links"]
        self.assertIn("exact digest match", complete["R"])
        self.assertIn("verified projection", complete["O"])
        excerpt = self.cases["excerpt"]
        self.assertIn("absent", excerpt["links"]["R"])
        self.assertEqual(excerpt["links"]["O"], complete["O"])
        self.assertIn("DIGEST MISMATCH", self.cases["crossed"]["links"]["R"])
        changed = refs.record_links(
            excerpt["inputs"]
            | {"captured.json": self.cases["split-4"]["inputs"]["captured.json"]},
            excerpt["claim"]["subject"],
            self.earlier["source_records"],
        )
        self.assertIn("PROJECTION MISMATCH", changed["O"])

    def test_cross_job_or_altered_pins_stop_reference_generation(self):
        case = self.cases["excerpt"]
        for field in (
            "job_id",
            "artifact_sha256",
            "result_sha256",
            "request_sha256",
            "tool",
        ):
            with self.subTest(field=field), self.assertRaises(ValueError):
                refs.record_links(
                    case["inputs"],
                    case["claim"]["subject"] | {field: "wrong"},
                    self.earlier["source_records"],
                )

    def test_return_requires_the_parent_question_and_exact_delta(self):
        partial = self.cases["partial"]
        parent = self.static["jobs"]["split-5"]
        response = partial["response"]
        self.assertIn("supplied tool-005.request.json", partial["links"]["D"])
        self.assertIn("absent", partial["links"]["R"])
        self.assertIn("declined", self.cases["reply-7"]["links"]["D"])
        for edit in (
            {"receiver": "decline"},
            {"first": response["first"] | {"package_id": "wrong"}},
            {"review": response["review"] | {"request": "different"}},
            {"additional_files": self.cases["reply-5"]["response"]["additional_files"]},
        ):
            altered = response | edit
            inputs = partial["inputs"] | {
                "return.json": refs.digest(refs.packet(altered))
            }
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                refs.return_link(inputs, parent, altered, partial["claim"]["subject"])

    def test_replay_binds_prompt_and_packet_local_keys(self):
        pairs = refs.replay()
        self.assertEqual(set(pairs), set(self.cases))
        case, plain, linked, scoped = pairs["excerpt"]
        self.assertEqual(plain["snapshot_id"], scoped["snapshot_id"])
        self.assertNotEqual(linked["contract"], scoped["contract"])
        basis = self.static["jobs"][case["basis"]]
        with self.assertRaisesRegex(ValueError, "packet"):
            refs.check_report(scoped, case, basis, linked=True)
        other = deepcopy(linked)
        other["advice"]["citations"] = ["D"]
        self.assertEqual(refs.check_report(other, case, basis, linked=True), ["D"])
        failed = pairs["split-5"][3]
        self.assertTrue(failed["checks_passed"])
        self.assertIn("INVALID(invocation.json)", refs.citations(failed))

    def test_receiver_view_does_not_use_report_as_evidence(self):
        rows = refs.replay()["partial"]
        view = refs.comparison(*rows)
        facts = view["receiver"]
        self.assertNotEqual(
            facts["subject"]["job_id"], facts["requesting_review"]["job_id"]
        )
        self.assertEqual(facts["disclosure"], "supply")
        self.assertEqual(list(facts["additional_evidence"]), ["tool-005.request.json"])
        linked = deepcopy(rows[2])
        linked["advice"]["evidence"] = "Nothing supplied"
        with self.assertRaisesRegex(ValueError, "artifact"):
            refs.check_artifact(linked)

    def test_restrict_citations_to_this_packets_public_identifiers(self):
        case, _, _, failed = refs.replay()["split-5"]
        basis = self.static["jobs"][case["basis"]]
        fields = deepcopy(basis["shape"]["json-fields"]["fields"])
        keys = list(case["links"])
        fields["citations"] = {
            "min_items": 1,
            "max_items": len(keys),
            "item_enum": keys,
        }
        report = failed["advice"]
        self.assertEqual(len(failed["unknown_keys"]), 3)
        self.assertIn("D", self.cases["reply-5"]["links"])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "review.json"
            for citations in (report["citations"], ["D"], ["I", "R"]):
                with self.subTest(citations=citations):
                    data = json.dumps(report | {"citations": citations})
                    arguments = {"path": path.name, "content": data}
                    # Keep the incorrect factual judgment even in the valid subset.
                    path.write_text(data)
                    with redirect_stdout(StringIO()) as output:
                        status = check(path, fields)
                    if citations == ["I", "R"]:
                        check_write(arguments, fields)
                        self.assertEqual(status, 0)
                    else:
                        with self.assertRaises(ValueError) as error:
                            check_write(arguments, fields)
                        self.assertEqual(status, 1)
                        self.assertIn(
                            "citations[0] must be one of Q, R, I", str(error.exception)
                        )
                        self.assertIn(str(error.exception), output.getvalue())
