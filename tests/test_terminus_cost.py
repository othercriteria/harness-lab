"""Synthetic llama.cpp interval and Harbor receipts for the #483 recovery."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from harness_lab.observatory.harbor import HarborSource


def generation(task, prompt, tokens, ms="10.00", truncated=0):
    return f"""I srv  server_strea: conv_id= (empty=1)
I slot launch_slot_: id  0 | task -1 | sampler params:
I slot launch_slot_: id  0 | task {task} | processing task, is_child = 0
I slot   operator(): id  0 | task {task} | new prompt, n_ctx_slot = 32768, n_keep = 0, task.n_tokens = {prompt}
I slot print_timing: id  0 | task {task} | prompt eval time = 20.00 ms / 9 tokens
I slot print_timing: id  0 | task {task} | n_gen = 7, tg = 100.0 t/s
I slot print_timing: id  0 | task {task} |        eval time = {ms} ms / {tokens} tokens
I slot      release: id  0 | task {task} | stop processing: n_tokens = {prompt + tokens - 1}, truncated = {truncated}
""".encode()


WARM = generation(0, 929, 1, "0.00")
FIRST = generation(5, 949, 326)
LOST = generation(1333, 3717, 29051, "268023.56", 1)
LAST = generation(10635, 3800, 183)


def save(path, **data):
    path.write_text(json.dumps(data))


def usage(prompt, completion):
    return {"prompt_tokens": prompt, "completion_tokens": completion}


class TerminusCostTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.trial = t = root / "trials/h78-case-run"
        self.session = s = root / "sessions/run"
        (t / "agent").mkdir(parents=True)
        s.mkdir(parents=True)
        self.source = HarborSource(t.parent)
        save(t / "config.json", agent={"name": "terminus-2"})
        save(
            s / "ready.json",
            owner={"port": 42, "identity": {"pid": 12}, "listener_inodes": [7]},
        )
        self.argv = ["server", "--parallel", "1", "--port", "42"]
        save(s / "launch.json", profile="test", argv=self.argv)
        save(s / f"{t.name}.client-time.json", returncode=0)
        save(t / "warmup.json", usage=usage(929, 1))
        self.timings = [10, 20]
        self.result = dict(
            trial_name=t.name,
            exception_info=None,
            finished_at="2026-12-19T23:48:08Z",
            verifier_result={"rewards": {"reward": 1}},
            agent_result={
                "n_input_tokens": 4749,
                "n_output_tokens": 509,
                "metadata": {
                    "n_episodes": 2,
                    "api_request_times_msec": self.timings,
                    "summarization_count": 0,
                },
            },
        )
        save(t / "result.json", **self.result)
        save(
            t / "agent/trajectory.json",
            steps=[
                {"source": "user"},
                {"source": "agent", "metrics": usage(949, 326)},
                {"source": "agent", "metrics": usage(3800, 183)},
            ],
            final_metrics={"total_prompt_tokens": 4749, "total_completion_tokens": 509},
        )
        (t / "trial.log").write_text("Output length exceeded: response truncated\n")
        self.record(WARM + FIRST + LOST + LAST)

    def record(self, data):
        # Other clients on the same server must never enter this comparison.
        (self.session / "server.log").write_bytes(LOST + data + b"cancelled\n")
        self.backend = {
            "source": "sessions/run/server.log",
            "byte_range": [len(LOST), len(LOST) + len(data)],
            "blocks": data.count(b"sampler params:"),
        }
        self.sampling()

    def sampling(self):
        save(
            self.trial / "sampling.json",
            schema="harbor-sampling-v1",
            runner="terminus-2",
            profile="test",
            backend=self.backend,
        )

    def cost(self):
        summary = self.source.trace("panel", self.trial.name)["summary"]
        self.assertEqual(summary["upstream_reward"], 1)
        return summary["terminus_cost"]

    def unknown(self):
        cost = self.cost()
        self.assertEqual(cost["status"], "unknown", cost)
        self.assertEqual(cost["harbor_tokens"], 509)
        self.assertNotIn("extra_tokens", cost)
        self.assertNotIn("server_tokens", cost)

    def test_one_recovered_context_fill_and_exact_match(self):
        self.assertEqual(
            self.cost(),
            dict(
                status="unrepresented",
                harbor_tokens=509,
                harbor_episodes=2,
                server_generations=3,
                server_tokens=29560,
                extra_tokens=29051,
                extra_decode_seconds=268.02356,
            ),
        )
        self.record(WARM + FIRST + LAST)
        self.unknown()  # Warning without a discarded call.
        (self.trial / "trial.log").write_text("")
        self.assertEqual(
            self.cost(),
            dict(
                status="matched",
                harbor_tokens=509,
                harbor_episodes=2,
                server_generations=2,
                server_tokens=509,
                extra_tokens=0,
                extra_decode_seconds=0,
            ),
        )

    def test_invalid_or_unmatched_intervals(self):
        for why, data in {
            "no warmup": FIRST + LOST + LAST,
            "wrong warmup": generation(0, 900, 1) + FIRST + LOST + LAST,
            "extra": WARM + FIRST + generation(50, 1400, 50) + LOST + LAST,
            "cancel": WARM + FIRST + LOST + b"srv cancel task 1333\n" + LAST,
            "partial": WARM + FIRST + LOST + LAST.rsplit(b"I slot", 1)[0],
            "wrong task": WARM
            + FIRST
            + LOST
            + LAST.replace(b"10635 | stop", b"99 | stop"),
            "unmarked": WARM
            + FIRST
            + LOST.replace(b"truncated = 1", b"truncated = 0")
            + LAST,
            "not full": WARM + FIRST + generation(12, 100, 100, truncated=1) + LAST,
            "wrong prompt": WARM + FIRST + LOST + generation(10635, 3801, 183),
            "same totals": WARM
            + generation(5, 949, 183)
            + LOST
            + generation(10635, 3800, 326),
            "slot": WARM + FIRST + LOST + LAST.replace(b"id  0", b"id  1"),
        }.items():
            with self.subTest(why):
                self.record(data)
                self.unknown()

    def test_failed_or_inconsistent_native_usage(self):
        save(
            self.trial / "result.json",
            **{
                **self.result,
                "exception_info": {"exception_type": "AgentTimeoutError"},
            },
        )
        self.unknown()
        self.timings.append(21)
        save(self.trial / "result.json", **self.result)
        self.unknown()

    def test_no_warning_or_no_successful_client(self):
        log = self.trial / "trial.log"
        warning = log.read_bytes()
        log.write_bytes(b"")
        self.unknown()
        log.write_bytes(warning)
        save(self.session / f"{self.trial.name}.client-time.json", returncode=1)
        self.unknown()

    def test_repeated_lengths_cannot_identify_an_extra_call(self):
        repeated = generation(5, 3717, 29051)
        self.record(WARM + repeated + LOST + LAST)
        trajectory = self.trial / "agent/trajectory.json"
        native = json.loads(trajectory.read_text())
        native["steps"][1]["metrics"] = usage(3717, 29051)
        native["final_metrics"].update(
            total_prompt_tokens=7517, total_completion_tokens=29234
        )
        save(trajectory, **native)
        path = self.trial / "result.json"
        result = json.loads(path.read_text())
        result["agent_result"].update(n_input_tokens=7517, n_output_tokens=29234)
        save(path, **result)
        self.assertEqual(self.cost()["status"], "unknown")

    def test_source_bounds_ownership_and_symlinks(self):
        for field, value in [
            ("source", "sessions/../run/server.log"),
            ("blocks", 3),
            ("byte_range", [0, 9000000]),
            ("byte_range", [-1, 42]),
        ]:
            with self.subTest(field), patch.dict(self.backend, {field: value}):
                self.sampling()
                self.unknown()
        self.sampling()
        with patch("harness_lab.observatory.terminus.MAX_INTERVAL", 64):
            self.unknown()
        self.argv[2] = "2"
        save(self.session / "launch.json", profile="test", argv=self.argv)
        self.unknown()
        self.argv[2] = "1"
        save(self.session / "launch.json", profile="test", argv=self.argv)
        log = self.session / "server.log"
        log.symlink_to(log.rename(log.with_suffix(".real")))
        self.unknown()

    def test_only_selected_completed_trace_reads_server_receipts(self):
        with patch(
            "harness_lab.observatory.harbor.terminus_cost", side_effect=AssertionError
        ):
            self.source.trace_summary(self.trial / "agent", include_evidence=False)
            (self.trial / "result.json").unlink()
            self.assertNotIn(
                "terminus_cost", self.source.trace("panel", self.trial.name)["summary"]
            )
