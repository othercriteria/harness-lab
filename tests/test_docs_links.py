"""Offline checks for the inline links and ATX headings used in reader guides."""

import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit

from harness_lab.operator.docs_spacing import prose_lines

ROOT = Path(__file__).resolve().parents[1]
MAIN = re.compile(r"^https://github\.com/othercriteria/harness-lab/(?:blob|tree)/main/")
LINK = re.compile(r"\]\(([^()\s]+)\)")
HEADING = re.compile(r"^ {0,3}#{1,6}\s+(.+)$")


def heading_ids(path):
    ids = set()
    for _, line in prose_lines(path):
        if heading := HEADING.match(line):
            text = re.sub(r"\s+#+$", "", heading[1].strip())
            slug = re.sub(r"[^\w -]", "", text.lower()).replace(" ", "-")
            candidate = slug
            suffix = 0
            while candidate in ids:
                suffix += 1
                candidate = f"{slug}-{suffix}"
            ids.add(candidate)
    return ids


def link_errors(root):
    """Follow local targets and this repository’s main URLs without fetching them."""
    guides = [root / "README.md", root / "SNAPSHOT.md"]
    for folder in ("docs", "examples"):
        guides.extend(sorted((root / folder).rglob("*.md")))
    anchors = {}
    for source in guides:
        if source.name == "brief.md":
            continue
        for number, line in prose_lines(source):
            for link in LINK.findall(re.sub(r"`[^`]*`", "", line)):
                url = urlsplit(MAIN.sub("/", link))
                if url.scheme or url.netloc:
                    continue
                path = unquote(url.path)
                location = f"{source.relative_to(root)}:{number}: {link}"
                if path.startswith("/"):
                    target = root / path.lstrip("/")
                else:
                    target = source.parent / path if path else source
                target = target.resolve()
                if not target.is_relative_to(root) or not target.exists():
                    yield f"{location}: missing target in checkout"
                elif url.fragment and target.suffix == ".md":
                    if target not in anchors:
                        anchors[target] = heading_ids(target)
                    if unquote(url.fragment) not in anchors[target]:
                        yield f"{location}: missing heading"


class GuideLinks(unittest.TestCase):
    def test_published_links(self):
        errors = list(link_errors(ROOT))
        self.assertFalse(errors, "\n".join(errors))

    def checkout(self):
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        (root / "SNAPSHOT.md").touch()
        return root

    def test_reader_path(self):
        root = self.checkout()
        (root / "README.md").write_text("[Start](docs/setup.md#try-it)\n")
        guide = root / "docs/setup.md"
        guide.parent.mkdir()
        guide.write_text("# Try it!\n[Again](#try-it-1)\n## Try it\n")
        self.assertEqual(list(link_errors(root)), [])
        guide.write_text("# Renamed\n~~~md\n# Try it\n[Missing](missing)\n~~~\n")
        self.assertEqual(
            list(link_errors(root)),
            ["README.md:1: docs/setup.md#try-it: missing heading"],
        )
        guide.unlink()
        self.assertEqual(
            list(link_errors(root)),
            ["README.md:1: docs/setup.md#try-it: missing target in checkout"],
        )

    def test_scope(self):
        root = self.checkout()
        (root / "SNAPSHOT.md").write_text("# See `this`\n")
        (root / "README.md").write_text(
            "[Link](SNAPSHOT.md#see-this) and `[literal](missing)`\n"
            "[Past](https://github.com/othercriteria/harness-lab/blob/619daa2/old.md)\n"
            "[Live](https://github.com/othercriteria/harness-lab/blob/main/old.md)\n"
        )
        for name in ("tasks/demo/public/task.md", "examples/demo/brief.md"):
            path = root / name
            path.parent.mkdir(parents=True)
            path.write_text("[Fixture](missing)\n")
        errors = list(link_errors(root))
        self.assertEqual(len(errors), 1)
        self.assertIn("README.md:3:", errors[0])

    def test_nested_example(self):
        root = self.checkout()
        (root / "README.md").write_text("# Overview")
        guide = root / "examples/demo/README.md"
        guide.parent.mkdir(parents=True)
        guide.write_text(
            "[Back](../../README.md#overview) [Up](../) [Outside](../../../oops)"
        )
        self.assertEqual(
            list(link_errors(root)),
            ["examples/demo/README.md:1: ../../../oops: missing target in checkout"],
        )
