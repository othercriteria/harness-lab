"""Review diffs keep exact hunk coordinates and account for excluded files."""

import hashlib
import json
import unittest
from unittest.mock import patch

import harness_lab.bounded_diff as bd


class FileDiffTests(unittest.TestCase):
    def test_empty_side_coordinates(self):
        added, _ = bd.file_diff("a", None, b"x\n")
        removed, _ = bd.file_diff("a", b"x\n", None)
        self.assertIn("@@ -0,0 +1 @@\n+x\n", added)
        self.assertIn("@@ -1 +0,0 @@\n-x\n", removed)

    def test_distant_edits_have_one_hunk_with_three_lines_of_context(self):
        prefix = b"0\n1\n2\n3\n4\n"
        middle = b"same\n" * 7
        suffix = b"5\n6\n7\n8\n"
        old = prefix + b"a\n" + middle + b"b\n" + suffix
        new = prefix + b"c\n" + middle + b"d\n" + suffix
        text, fallback = bd.file_diff("a.txt", old, new)
        self.assertFalse(fallback)
        self.assertEqual(
            text,
            "--- before/a.txt\n+++ after/a.txt\n@@ -3,15 +3,15 @@\n"
            " 2\n 3\n 4\n-a\n"
            + "-same\n" * 7
            + "-b\n+c\n"
            + "+same\n" * 7
            + "+d\n 5\n 6\n 7\n",
        )

    def test_only_lf_splits_lines_and_each_missing_terminator_is_marked(self):
        text, _ = bd.file_diff("a", b"a\r\nx\rb", b"a\r\nx\rc")
        self.assertIn(
            "@@ -1,2 +1,2 @@\n a\r\n-x\rb\n\\ No newline at end of file\n"
            "+x\rc\n\\ No newline at end of file\n",
            text,
        )

    def test_binary_fallback_preserves_file_identity(self):
        for data in (b"a\x00b", b"\xff"):
            with self.subTest(data=data):
                text, fallback = bd.file_diff("a", data, None)
                self.assertTrue(fallback)
                self.assertIn("Binary file", text)
                info = json.loads(text.split(": ", 1)[1])
                self.assertEqual(
                    info["before"]["sha256"], hashlib.sha256(data).hexdigest()
                )
                self.assertEqual(info["before"]["bytes"], len(data))
                self.assertIsNone(info["after"])

    def test_nonliteral_filename(self):
        text, fallback = bd.file_diff("bad\nname", b"a\n", b"b\n")
        self.assertTrue(fallback)
        self.assertIn("nonliteral filename", text)
        self.assertNotIn("bad\nname", text)

    @patch.object(bd, "MAX_FILE_INPUT_BYTES", 10)
    def test_input_limit_counts_both_sides(self):
        self.assertFalse(bd.file_diff("a", b"12345", b"67890")[1])
        text, fallback = bd.file_diff("a", b"123456", b"67890")
        self.assertTrue(fallback)
        self.assertIn("input limit", text)

    @patch.object(bd, "MAX_FILE_LINES", 2)
    def test_line_limit_applies_per_side(self):
        self.assertFalse(bd.file_diff("a", b"a\nb\n", b"a\nx\n")[1])
        text, fallback = bd.file_diff("a", b"a\nb\nc\n", b"a\nb\nd\n")
        self.assertTrue(fallback)
        self.assertIn("line limit", text)


class DiffViewTests(unittest.TestCase):
    def test_inclusive_display_budget_counts_utf8_bytes(self):
        change = ("a", b"x\n", "é\n".encode())
        text, _ = bd.file_diff(*change)
        size = len(text.encode())
        # The display reserves 256 bytes for its truncation notice.
        with patch.object(bd, "MAX_DIFF_BYTES", size + 256):
            view = bd.DiffView()
            view.add(*change)
            self.assertEqual(view.bytes, size)
            self.assertEqual(view.render(), text)
            view.add("unchanged", b"x", b"x")
            view.add("b", None, b"x")
            self.assertEqual(view.omitted_files, 1)
        with patch.object(bd, "MAX_DIFF_BYTES", size + 255):
            view = bd.DiffView()
            view.add(*change)
            self.assertEqual(view.bytes, 0)
            self.assertEqual(view.omitted_files, 1)

    def test_oversized_file_leaves_room_for_later_changes(self):
        binary = ("a", None, b"\0")
        small = ("b", None, b"ok\n")
        expected = bd.file_diff(*binary)[0] + bd.file_diff(*small)[0]
        with patch.object(bd, "MAX_DIFF_BYTES", 256 + len(expected.encode())):
            view = bd.DiffView()
            view.add(*binary)
            view.add("too-big", b"\0", b"changed")
            view.add(*small)
        self.assertEqual(view.fallback_files, 1)
        self.assertEqual(view.omitted_files, 1)
        self.assertEqual(view.bytes, len(expected.encode()))
        self.assertTrue(view.render().startswith(expected))
        self.assertIn("1 changed file(s) omitted", view.render())
