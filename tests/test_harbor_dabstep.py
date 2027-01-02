"""No network, Docker or dataset required to check DABstep staging."""

import hashlib
import io
import tempfile
import tomllib
import unittest
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

dab = import_module("examples.harbor-terminus.dabstep")
prepare = import_module("examples.harbor-terminus.prepare")


class DabstepTests(unittest.TestCase):
    def test_download_once_revalidate_cache_and_exclude_other_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache = root / "cache"
            with (
                patch.object(dab, "CONTEXT", {"a": hashlib.sha256(b"ok").hexdigest()}),
                patch.object(
                    dab.urllib.request, "urlopen", return_value=io.BytesIO(b"ok")
                ) as get,
            ):
                dab.stage_context(cache, root / "first")
                (cache / "extra").write_bytes(b"other")
                dab.stage_context(cache, root / "second")
                self.assertEqual(list((root / "second").iterdir()), [root / "second/a"])
                (cache / "a").write_bytes(b"changed")
                with self.assertRaisesRegex(ValueError, "cached"):
                    dab.stage_context(cache, root / "third")
                get.assert_called_once()
                self.assertIn(dab.REVISION, get.call_args.args[0])

    def test_unchanged_launcher_and_only_answer_transferred(self):
        task = "dabstep-49"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            (source / "tests").mkdir(parents=True)
            (source / "tests/test.sh").write_text("original")
            (source / "environment").mkdir()
            (source / "environment/Dockerfile").write_bytes(b"upstream")
            (source / "task.toml").write_text(
                '[task]\nname="adyen/49"\n[agent]\ntimeout_sec=1800\n'
                "[verifier]\ntimeout_sec=600\n[environment]\nallow_internet = true\n"
            )
            with self.assertRaisesRegex(ValueError, "DABstep"):
                prepare.prepare_task(root, task, source)
            with (
                patch.object(
                    dab, "DOCKERFILE", hashlib.sha256(b"upstream").hexdigest()
                ),
                patch.object(dab, "stage_context"),
                patch.object(prepare, "resolve_image", return_value={"Id": "base"}),
                patch.object(prepare, "build_images") as build,
            ):
                prepare.prepare_task(root, task, source)
            cfg = tomllib.loads(build.call_args.args[4])
            self.assertEqual(cfg["agent"]["timeout_sec"], 1800)
            self.assertEqual(cfg["verifier"]["timeout_sec"], 600)
            self.assertFalse(cfg["environment"]["allow_internet"])
            self.assertFalse(cfg["verifier"]["environment"]["allow_internet"])
            self.assertEqual(prepare.TASKS[task]["artifacts"], ["/app/answer.txt"])
            stage = root / "build" / task
            self.assertEqual((stage / "tests/test.sh").read_text(), "original")
            agent, verifier = (
                (stage / "Dockerfile").read_text().split("FROM runtime AS verifier")
            )
            self.assertIn("COPY data/", agent)
            self.assertNotIn("COPY tests", agent)
            self.assertIn("COPY tests", verifier)
