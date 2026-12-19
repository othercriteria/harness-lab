import copy
import unittest

from harness_lab.observatory.replies import reply_preview


class ReplyPreviewTests(unittest.TestCase):
    def test_basic_content_and_reasoning(self):
        result = reply_preview(
            {"content": "hello", "reasoning_content": "thinking", "other": 1}
        )
        self.assertEqual(result, {"content": "hello", "reasoning": "thinking"})

    def test_missing_and_non_string_fields_become_empty(self):
        self.assertEqual(reply_preview({}), {"content": "", "reasoning": ""})
        self.assertEqual(
            reply_preview({"content": None, "reasoning_content": 42}),
            {"content": "", "reasoning": ""},
        )
        self.assertEqual(
            reply_preview({"content": ["x"], "reasoning_content": b"y"}),
            {"content": "", "reasoning": ""},
        )

    def test_both_fields_together_truncated_independently(self):
        content = "C" * 12000 + "!" + "Z" * 12000
        reasoning = "R" * 12000 + "!" * 14374 + "T" * 12000
        result = reply_preview({"content": content, "reasoning_content": reasoning})
        self.assertEqual(
            result["display_omissions"],
            {
                "content": {"original_chars": 24001, "omitted_chars": 1},
                "reasoning": {"original_chars": 38374, "omitted_chars": 14374},
            },
        )
        # Head and tail preserved, marker on its own line in between.
        for text, head_char, tail_char in (
            (result["content"], "C", "Z"),
            (result["reasoning"], "R", "T"),
        ):
            lines = text.split("\n")
            self.assertEqual(len(lines), 3)
            self.assertEqual(lines[0], head_char * 12000)
            self.assertEqual(lines[2], tail_char * 12000)
            self.assertIn("display", lines[1])
        self.assertIn("1", result["content"].split("\n")[1])
        self.assertIn("14374", result["reasoning"].split("\n")[1])

    def test_only_shortened_field_is_reported(self):
        result = reply_preview({"content": "short", "reasoning_content": "x" * 24001})
        self.assertEqual(result["content"], "short")
        self.assertEqual(
            result["display_omissions"],
            {"reasoning": {"original_chars": 24001, "omitted_chars": 1}},
        )

    def test_unicode_preserved_by_code_points(self):
        # Multi-byte / astral characters count as one code point each.
        text = "é😀" * 12000  # exactly 24000 code points
        result = reply_preview({"content": text, "reasoning_content": text})
        self.assertEqual(result["content"], text)
        self.assertEqual(result["reasoning"], text)
        self.assertNotIn("display_omissions", result)

        long_text = "é😀" * 12001  # 24002 code points, 2 omitted
        result = reply_preview({"content": long_text})
        self.assertEqual(
            result["display_omissions"],
            {"content": {"original_chars": 24002, "omitted_chars": 2}},
        )
        head, marker, tail = result["content"].split("\n")
        self.assertEqual(head, "é😀" * 6000)
        self.assertEqual(tail, "é😀" * 6000)
        self.assertIn("display", marker)
        self.assertIn("2", marker)

    def test_input_is_unchanged_and_result_is_new(self):
        message = {
            "content": "a" * 24001,
            "reasoning_content": "short",
            "extra": {"nested": [1, 2]},
        }
        snapshot = copy.deepcopy(message)
        result = reply_preview(message)
        self.assertEqual(message, snapshot)
        self.assertIsNot(result, message)
        self.assertEqual(set(result), {"content", "reasoning", "display_omissions"})
