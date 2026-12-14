"""Registration preserves existing panels and rejects invalid updates."""

import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from harness_lab.observatory.harbor_registry import (
    RegisteredCatalog,
    read_roots,
    register,
)


def make_panel(base: Path, name: str) -> Path:
    """Create a minimal real Harbor panel with a trials/ subdirectory."""
    panel = base / name
    trial = panel / "trials" / "first"
    trial.mkdir(parents=True)
    (trial / "config.json").write_text(
        json.dumps(
            {
                "agent": {"name": "terminus-2", "model_name": "test"},
                "task": {"name": "test"},
            }
        )
    )
    return panel


class HarborRegistrationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.registry = self.tmp / "harbor.json"

    def test_adding_two_panels_preserves_both(self):
        first = make_panel(self.tmp, "alpha")
        register(self.registry, first)
        self.assertTrue(self.registry.is_file())
        second = make_panel(self.tmp, "beta")
        register(self.registry, second)

        self.assertCountEqual(
            read_roots(self.registry), [first.resolve(), second.resolve()]
        )

    def test_repeated_registration_including_alias_changes_no_bytes(self):
        panel = make_panel(self.tmp, "alpha")
        register(self.registry, panel)
        before = self.registry.read_bytes()

        # Exact repeat registration must not alter published bytes.
        register(self.registry, panel)
        self.assertEqual(self.registry.read_bytes(), before)

        # A path alias (symlink) for the same panel must also be a no-op.
        alias = self.tmp / "alpha-alias"
        alias.symlink_to(panel, target_is_directory=True)
        register(self.registry, alias)
        self.assertEqual(self.registry.read_bytes(), before)

        self.assertEqual(read_roots(self.registry), [panel.resolve()])

    def test_invalid_panel_leaves_prior_bytes_intact(self):
        good = make_panel(self.tmp, "alpha")
        register(self.registry, good)
        before = self.registry.read_bytes()
        roots_before = read_roots(self.registry)

        # Panel without a trials/ directory: validation must fail and the
        # previously published registry must be left byte-for-byte intact.
        missing = self.tmp / "missing-trials"
        missing.mkdir()
        with self.assertRaises(ValueError):
            register(self.registry, missing)
        self.assertEqual(self.registry.read_bytes(), before)
        self.assertEqual(read_roots(self.registry), roots_before)

        # Panel whose trials/ is a symlink instead of a real directory.
        symlinked = self.tmp / "symlinked-trials"
        real_trials = self.tmp / "real-trials"
        real_trials.mkdir()
        symlinked.mkdir()
        (symlinked / "trials").symlink_to(real_trials, target_is_directory=True)
        with self.assertRaises(ValueError):
            register(self.registry, symlinked)
        self.assertEqual(self.registry.read_bytes(), before)
        self.assertEqual(read_roots(self.registry), roots_before)

    def test_damaged_registry_is_not_overwritten(self):
        damaged = b"{ this is not a valid registry"
        self.registry.write_bytes(damaged)
        panel = make_panel(self.tmp, "alpha")
        with self.assertRaises(ValueError):
            register(self.registry, panel)
        # A damaged registry must never be silently replaced.
        self.assertEqual(self.registry.read_bytes(), damaged)

    def test_concurrent_additions_are_both_published(self):
        panels = [make_panel(self.tmp, name) for name in ("alpha", "beta")]
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda panel: register(self.registry, panel), panels))
        self.assertCountEqual(read_roots(self.registry), panels)

    def test_live_catalog_preserves_working_view_and_recovers(self):
        first = make_panel(self.tmp, "alpha")
        second = make_panel(self.tmp, "beta")
        register(self.registry, first)
        viewer = RegisteredCatalog(self.registry)
        original, warning = viewer.current()
        self.assertIsNone(warning)

        # A catalog with a present but unreadable scored trial would break the HTTP view.
        config = second / "trials/first/config.json"
        good = config.read_bytes()
        config.write_text('{"agent":{"name":"terminus-2"}}')
        with self.assertRaises(ValueError):
            register(self.registry, second)
        self.assertEqual(read_roots(self.registry), [first])
        self.registry.write_text(json.dumps([str(first), str(second)]))
        previous, warning = viewer.current()
        self.assertIs(previous, original)
        self.assertIn("previous Harbor panel list", warning)
        self.assertEqual(previous.runs()["total"], 1)

        config.write_bytes(good)
        current, warning = viewer.current()
        self.assertIsNone(warning)
        self.assertEqual(current.runs()["total"], 2)
        (row,) = current.run("beta")["trials"]
        self.assertEqual(
            (row["runner"], row["task"], row["state"]),
            ("Terminus-2", "test", "result pending"),
        )


if __name__ == "__main__":
    unittest.main()
