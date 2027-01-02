"""Tests for maintained Markdown prose spacing checks."""

import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from harness_lab.operator.docs_spacing import check_spacing

SOURCE_ROOT = Path(__file__).resolve().parents[1]


class DocsSpacing(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()

    def write(self, relative, text):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def test_nested_example_and_existing_scopes(self):
        self.write("README.md", "# Overview\nwith3 examples\n")
        self.write("docs/setup.md", "Completed2 steps\n")
        self.write(
            "examples/walkthrough/nested/guide.md",
            "# Guide\n\nreached3 steps\n2tokens remain\n",
        )
        self.assertEqual(
            check_spacing(self.root),
            [
                "README.md:2: check spacing: with3 examples",
                "docs/setup.md:1: check spacing: Completed2 steps",
                "examples/walkthrough/nested/guide.md:3: check spacing: reached3 steps",
                "examples/walkthrough/nested/guide.md:4: check spacing: 2tokens remain",
            ],
        )

    def test_example_fixtures_archives_and_literals_are_skipped(self):
        self.write("examples/demo/brief.md", "completed2 prompt text\n")
        self.write("examples/demo/nested/brief.md", "2tokens prompt text\n")
        self.write("examples/demo/archive/old.md", "reached3 historical text\n")
        self.write("docs/archive/old.md", "completed2 historical text\n")
        self.write(
            "examples/demo/guide.md",
            "# Guide\n"
            "```text\ncompleted2 fenced text\n```\n"
            "Use `2tokens` and [a link](reached3) or https://example.test/2tokens.\n",
        )
        self.assertEqual(check_spacing(self.root), [])

    def test_cli_entry_point_in_disposable_checkout(self):
        checkout = self.root / "checkout"
        for name in (
            "scripts/check_docs_spacing.py",
            "scripts/harness_lab.py",
            "harness_lab/__init__.py",
            "harness_lab/operator/__init__.py",
            "harness_lab/operator/docs_spacing.py",
        ):
            dest = checkout / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(SOURCE_ROOT / name, dest)

        def invoke():
            return subprocess.run(
                [sys.executable, "-EBS", checkout / "scripts/check_docs_spacing.py"],
                cwd=self.root, capture_output=True, text=True, timeout=10,
            )

        guide = checkout / "examples/walkthrough/nested/guide.md"
        guide.parent.mkdir(parents=True)
        guide.write_text("# Guide\n\nCompleted 2 steps.\n", encoding="utf-8")
        passed = invoke()
        self.assertEqual(passed.returncode, 0, passed.stderr)
        self.assertEqual(passed.stdout, "")
        self.assertEqual(passed.stderr, "")

        guide.write_text("# Guide\n\nreached3 steps\n", encoding="utf-8")
        failed = invoke()
        self.assertEqual(failed.returncode, 1)
        self.assertEqual(failed.stdout, "")
        self.assertEqual(
            failed.stderr,
            "examples/walkthrough/nested/guide.md:3: check spacing: reached3 steps\n",
        )

    def test_clean_nested_example(self):
        self.write(
            "examples/demo/nested/guide.md",
            "# Guide\n\nCompleted 2 steps and 2 tokens remain.\n",
        )
        self.assertEqual(check_spacing(self.root), [])


if __name__ == "__main__":
    unittest.main()
