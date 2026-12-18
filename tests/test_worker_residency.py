"""Check potential residency savings against a hand-calculated job timeline."""

import hashlib
import json
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

from harness_lab.inference.residency import (
    dispatch_phases,
    job_timing,
    opportunity,
    price,
)

START = datetime(2026, 1, 1, tzinfo=UTC)


def row(job_id, submitted, completed, load):
    dispatch = completed - submitted
    return {
        "id": job_id,
        "session": "one-session",
        "server_key": "same-server",
        "submitted": (START + timedelta(seconds=submitted)).isoformat(),
        "completed": (START + timedelta(seconds=completed)).isoformat(),
        "dispatch": dispatch,
        "load": load,
        "cleanup_verified": True,
        "other_model_displaced": False,
        "seconds": {"load_to_ready": load, "other_dispatch": dispatch - load},
    }


def abc():
    return [row("A", 0, 12, 4), row("B", 14, 17, 1), row("C", 20, 29, 2)]


def link_ids(links):
    return [(a["id"], b["id"], gap) for a, b, gap in links]


class DispatchTimingTest(unittest.TestCase):
    def setUp(self):
        self.state = dict(
            state="completed",
            cleanup_verified=True,
            submitted_monotonic=100,
            dispatch_seconds=40,
        )
        self.summary = dict(
            completed=True,
            server_stopped=True,
            client_stopped=True,
            trials=[dict(process_wall_seconds=16)],
            resources_after=dict(monotonic=135),
            model_load_seconds=12,
            weight_verification_seconds=1,
            prefix_warmup=dict(process_wall_seconds=3),
        )
        self.trial = dict(task_wall_seconds=15, verification_wall_seconds=2)

    def phases(self):
        return dispatch_phases(self.state, {"monotonic": 102}, self.summary, self.trial)

    def test_no_double_billing_verification_and_prefix(self):
        result = self.phases()
        self.assertEqual(result["gap"], 25)
        self.assertEqual(result["verification_within_task"], 2)
        self.assertEqual(
            result["outside_task"],
            dict(
                before_owner=2,
                weights=1,
                load=12,
                prefix_warmup=3,
                client_extra=1,
                owner_other=1,
                after_owner=5,
            ),
        )
        self.assertEqual(sum(result["outside_task"].values()), result["gap"])
        del self.summary["prefix_warmup"]
        self.assertEqual(self.phases()["outside_task"]["owner_other"], 4)

    def test_read_timing_checks_both_summary_receipts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            identifier = "a" * 32
            job = root / "delegation/jobs" / identifier
            job.mkdir(parents=True)
            exp = root / "runs" / ("delegate-" + identifier) / "experiment"
            trial = exp / "trial-00-delegated-task"
            trial.mkdir(parents=True)
            (job / "state.json").write_text(
                json.dumps(self.state | {"job_id": identifier})
            )
            (exp / "resources-before.json").write_text('{"monotonic":102}')
            files = {
                exp / "summary.json": self.summary | {"profile": "example"},
                trial / "summary.json": self.trial,
            }
            receipts = {}
            for path, data in files.items():
                path.write_text(json.dumps(data))
                receipts[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
            (job / "closure.json").write_text(
                json.dumps(dict(verified=True, receipts=receipts))
            )
            self.assertEqual(job_timing(root, identifier)["seconds"], self.phases())
            for path, data in files.items():
                path.write_text("{}")
                with self.assertRaisesRegex(ValueError, "changed timing summary"):
                    job_timing(root, identifier)
                path.write_text(json.dumps(data))

    def test_ambiguous_or_overlapping_jobs_are_unavailable(self):
        for field, value in [
            ("trials", []),
            ("trials", self.summary["trials"] * 2),
            ("model_load_seconds", 15),
            ("model_load_seconds", float("nan")),
            ("client_stopped", False),
            ("resources_after", {"monotonic": 141}),
        ]:
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                dispatch_phases(
                    self.state,
                    {"monotonic": 102},
                    self.summary | {field: value},
                    self.trial,
                )
        self.state["cleanup_verified"] = False
        with self.assertRaises(ValueError):
            self.phases()


class OpportunityTest(unittest.TestCase):
    def test_two_adjacent_links(self):
        self.assertEqual(
            link_ids(opportunity(abc(), [], 10)), [("A", "B", 2), ("B", "C", 3)]
        )

    def test_link_gaps_are_absolute_epoch_differences(self):
        a, b, _ = abc()
        b["submitted"] = "2026-01-01T02:00:14+02:00"
        self.assertEqual(link_ids(opportunity([a, b], [], 10)), [("A", "B", 2)])

    def test_gap_exactly_at_limit_and_one_second_over(self):
        # A to B hits the two-second limit exactly. B to C takes three seconds.
        self.assertEqual(link_ids(opportunity(abc(), [], 2)), [("A", "B", 2)])

    def test_ineligible_middle_job_still_separates_neighbors(self):
        # A to C would fit the limit (8 s). None of these changes permits skipping B.
        for field, value in (
            ("session", "other"),
            ("server_key", "other"),
            ("cleanup_verified", False),
        ):
            with self.subTest(field=field):
                rows = abc()
                rows[1][field] = value
                self.assertEqual(opportunity(rows, [], 10), [])

        rows = abc()
        del rows[1]["seconds"]
        self.assertEqual(opportunity(rows, [], 10), [])

    def test_other_campaign_start_breaks_only_the_occupied_gap(self):
        # The A-to-B gap spans seconds 12 through 14, including both endpoints.
        for second in (12, 13, 14):
            with self.subTest(second=second):
                links = opportunity(abc(), [START.timestamp() + second], 10)
                self.assertEqual(link_ids(links), [("B", "C", 3)])

    def test_other_campaign_start_outside_gaps_keeps_both_links(self):
        links = opportunity(abc(), [START.timestamp() + 16], 10)
        self.assertEqual(link_ids(links), [("A", "B", 2), ("B", "C", 3)])

    def test_overlapping_job_drops_only_the_negative_gap_link(self):
        a, _, c = abc()
        links = opportunity([a, row("B", 11, 17, 1), c], [], 10)
        self.assertEqual(link_ids(links), [("B", "C", 3)])


class PriceTest(unittest.TestCase):
    def test_price_of_two_links(self):
        # Dispatch: A + B + C = 12 + 3 + 9. Potential avoided loads: B + C = 1 + 2.
        self.assertEqual(
            price(opportunity(abc(), [], 10)),
            {
                "links": 2,
                "sessions": 1,
                "batches": 1,
                "jobs_in_batches": 3,
                "dispatch_seconds_in_batches": 24,
                "later_load_seconds": 3,
                "inter_job_gap_seconds": 5,
                "links_with_displacement_on_either_job": 0,
            },
        )

    def test_price_of_two_separate_batches_in_one_session(self):
        # Both runs of adjacent jobs qualify. The long gap between B and C does not.
        a, b, _ = abc()
        c = row("C", 30, 39, 2)
        d = row("D", 40, 44, 3)
        links = opportunity([a, b, c, d], [], 10)
        self.assertEqual(link_ids(links), [("A", "B", 2), ("C", "D", 1)])
        result = price(links)
        self.assertEqual((result["sessions"], result["batches"]), (1, 2))
        self.assertEqual(result["later_load_seconds"], 4)

    def test_price_of_single_link(self):
        a, b, _ = abc()
        result = price([(a, b, 2)])
        self.assertEqual(result["jobs_in_batches"], 2)
        self.assertEqual(result["dispatch_seconds_in_batches"], 15)
        self.assertEqual(result["later_load_seconds"], 1)

    def test_price_counts_displacement_on_either_job(self):
        a, b, c = abc()
        b["other_model_displaced"] = True
        self.assertEqual(
            price([(a, b, 2), (b, c, 3)])["links_with_displacement_on_either_job"], 2
        )

    def test_price_of_empty_links(self):
        self.assertEqual(
            price([]),
            {
                "links": 0,
                "sessions": 0,
                "batches": 0,
                "jobs_in_batches": 0,
                "dispatch_seconds_in_batches": 0,
                "later_load_seconds": 0,
                "inter_job_gap_seconds": 0,
                "links_with_displacement_on_either_job": 0,
            },
        )


if __name__ == "__main__":
    unittest.main()
