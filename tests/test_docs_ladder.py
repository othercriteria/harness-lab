"""Match the working ladder table to the launcher's selected tasks and ceilings."""

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HEADER = re.compile(r"\|\s*Public brief\s*\|\s*Ceiling\s*\|")
TASK_LINK = re.compile(r"\[[^\]]+\]\(\.\./tasks/([^/]+)/public/task\.md\)")
CEILING = re.compile(r"([0-9]+)\s*s")


def check_ladder(markdown, tasks):
    diagnostics = []
    seen = set()
    lines = iter(enumerate(markdown.splitlines(), 1))
    for _, line in lines:
        if HEADER.match(line.strip()):
            break
    else:
        return ["missing Public brief / Ceiling table"]

    _, separator = next(lines, (None, ""))
    columns = separator.strip().strip("|").split("|")
    if len(columns) < 2 or not all(re.fullmatch(r":?-+:?", c.strip()) for c in columns):
        return ["missing ladder table separator"]

    for number, line in lines:
        line = line.strip()
        if not line.startswith("|"):
            break
        cells = [c.strip() for c in line.strip("|").split("|")]
        link = TASK_LINK.fullmatch(cells[0])
        if not link:
            diagnostics.append(f"line {number}: malformed task link {cells[0]!r}")
            continue
        task_id = link[1]
        if task_id in seen:
            diagnostics.append(f"line {number}: duplicate task {task_id}")
        seen.add(task_id)
        if task_id not in tasks:
            diagnostics.append(f"line {number}: unexpected task {task_id}")
            continue
        expected = tasks[task_id]["ceiling_seconds"]
        actual = cells[1] if len(cells) > 1 else ""
        match = CEILING.fullmatch(actual)
        if not match or match[1] != str(expected):
            diagnostics.append(
                f"line {number}: {task_id} ceiling {actual!r}, expected {expected} s"
            )
    for task_id in sorted(tasks.keys() - seen):
        diagnostics.append(f"missing task {task_id}")
    return diagnostics


class TestDocsLadder(unittest.TestCase):
    def test_live_document(self):
        markdown = (ROOT / "docs/ladder.md").read_text(encoding="utf-8")
        registry = (ROOT / "configs/ladder-recipes-v2.json").read_bytes()
        errors = check_ladder(markdown, json.loads(registry)["tasks"])
        self.assertFalse(
            errors, "docs/ladder.md vs ladder-recipes-v2.json\n" + "\n".join(errors)
        )

    header = "| Public brief | Ceiling | Notes |\n| --- | ---: | --- |\n"
    row = "| [Demo](../tasks/demo/public/task.md) | 42 s | 5 of 6 |\n"
    tasks = {"demo": {"ceiling_seconds": 42}}

    def test_changed_budget(self):
        for value in ("43 s", "42 min", ""):
            with self.subTest(value=value):
                doc = self.header + self.row.replace("42 s", value)
                self.assertIn("demo ceiling", check_ladder(doc, self.tasks)[0])

    def test_task_membership(self):
        for rows, expected in [
            ("", "missing task demo"),
            (self.row * 2, "duplicate task demo"),
            (self.row.replace("/demo/", "/new/"), "unexpected task new"),
            (self.row.replace("task.md", "other.md"), "malformed task link"),
        ]:
            with self.subTest(expected=expected):
                self.assertIn(expected, check_ladder(self.header + rows, self.tasks)[0])

    def test_only_the_working_table(self):
        other = "| Year | Outcome |\n| --- | --- |\n| 2026 | tested |\n\n"
        doc = other + self.header + self.row + "\n" + other
        self.assertEqual(check_ladder(doc, self.tasks), [])
