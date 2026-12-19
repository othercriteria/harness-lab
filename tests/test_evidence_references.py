"""Offline replay of receiver facts, independent of the adviser's conclusion."""

import json
import unittest
from copy import deepcopy
from importlib import import_module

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
