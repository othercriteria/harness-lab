"""Tests for maintained Markdown prose spacing checks."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from harness_lab.operator.docs_spacing import check_spacing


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

    def test_clean_nested_example(self):
        self.write(
            "examples/demo/nested/guide.md",
            "# Guide\n\nCompleted 2 steps and 2 tokens remain.\n",
        )
        self.assertEqual(check_spacing(self.root), [])


if __name__ == "__main__":
    unittest.main()
