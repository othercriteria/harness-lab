import json
import tempfile
import unittest
from pathlib import Path

from harness_lab.observatory.harbor import HarborCatalog

LABEL, TRIAL, PROFILE = "sess1", "trial1-sess1", "prof1"


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def make_trial(
    root, *, client_exit=7, closed=0, launch_profile=PROFILE, lock_profile=PROFILE
):
    trial = root / "trials" / TRIAL
    session = root / "sessions" / LABEL
    write(
        trial / "lock.json",
        {
            "agent": {
                "import_path": "harbor_mini:ExternalMini",
                "model_name": "test-model",
                "kwargs": {
                    "control": False,
                    "task_key": "task1",
                    "worker_profile": lock_profile,
                },
            }
        },
    )
    write(
        trial / "sampling.json",
        {
            "schema": "harbor-sampling-v1",
            "profile": PROFILE,
            "backend": {"source": f"sessions/{LABEL}/server.log"},
        },
    )
    write(session / "launch.json", {"profile": launch_profile})
    write(session / "server-closed.json", {"returncode": closed})
    write(session / f"{TRIAL}.client-time.json", {"returncode": client_exit})
    return root


class HarborStartupTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)

    def panel(self, name="panel-a", **kwargs):
        return make_trial(self.base / name, **kwargs)

    def assert_pending(self, root):
        cat = HarborCatalog([root])
        run = cat.run(root.name)
        self.assertEqual(run["trials"][0]["reward_status"], "pending")
        self.assertIsNone(run["trials"][0]["reward"])
        self.assertNotIn("startup", run["trials"][0]["state"])
        self.assertIn("Waiting", cat.trace(run["name"], TRIAL)["trace_note"])

    def test_failed_startup_no_reward_counted_once_not_waiting(self):
        cat = HarborCatalog([self.panel()])
        run = cat.run("panel-a")
        self.assertEqual(len(run["trials"]), 1)
        row = run["trials"][0]
        self.assertEqual(
            (row["reward"], row["reward_status"], row["stop_kind"]),
            (None, "missing", "startup"),
        )
        self.assertIn("client startup failed (exit 7)", row["state"])
        self.assertEqual(run["state"].count("client startup failure"), 1)
        trace = cat.trace("panel-a", TRIAL)
        self.assertEqual(trace["summary"]["startup_exit"], 7)
        self.assertIn("Client exited before Harbor started", trace["trace_note"])
        self.assertNotIn("Waiting", trace["trace_note"])

    def test_missing_closure_zero_and_boolean_client_exit(self):
        panel = self.panel()
        (panel / "sessions" / LABEL / "server-closed.json").unlink()
        self.assert_pending(panel)
        for code in (0, True, None):
            with self.subTest(code=code):
                self.assert_pending(self.panel(client_exit=code))

    def test_profile_mismatch(self):
        self.assert_pending(self.panel(launch_profile="other"))
        self.assert_pending(self.panel(lock_profile="other"))

    def test_unsafe_symlink_session(self):
        panel = self.panel()
        session = panel / "sessions" / LABEL
        session.symlink_to(session.rename(panel / "real"), target_is_directory=True)
        self.assert_pending(panel)

    def test_unsafe_path(self):
        panel = self.panel()
        path = panel / "trials" / TRIAL / "sampling.json"
        data = json.loads(path.read_text())
        data["backend"]["source"] = f"../sessions/{LABEL}/server.log"
        write(path, data)
        self.assert_pending(panel)

    def test_same_trial_name_in_other_panel_is_isolated(self):
        bad, pending = self.panel(), self.panel("panel-b")
        (pending / "sessions" / LABEL / f"{TRIAL}.client-time.json").unlink()
        cat = HarborCatalog([bad, pending])
        self.assertEqual(cat.run("panel-a")["trials"][0]["stop_kind"], "startup")
        self.assertEqual(cat.run("panel-b")["trials"][0]["reward_status"], "pending")

    def test_started_without_result_is_pending_not_startup(self):
        panel = self.panel()
        trial = panel / "trials" / TRIAL
        (trial / "config.json").write_bytes((trial / "lock.json").read_bytes())
        self.assert_pending(panel)

    def test_terminal_result_takes_precedence_over_startup_receipts(self):
        panel = self.panel()
        write(
            panel / "trials" / TRIAL / "result.json",
            {"verifier_result": {"rewards": {"reward": 1.0}}, "reward_valid": True},
        )
        cat = HarborCatalog([panel])
        row = cat.run("panel-a")["trials"][0]
        self.assertEqual(
            (row["reward"], row["reward_status"], row["stop_kind"]),
            (1.0, "valid", None),
        )
        self.assertNotIn("startup_exit", cat.trace("panel-a", TRIAL)["summary"])


if __name__ == "__main__":
    unittest.main()
