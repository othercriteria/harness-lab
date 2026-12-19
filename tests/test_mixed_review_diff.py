"""Binary notices are opaque records between complete text hunks."""

import unittest
from unittest.mock import patch

from harness_lab.bounded_diff import file_diff
from harness_lab.observatory.diff import review_diff


def text_hunk(name):
    old = "".join(f"line{i}\n" for i in range(50)).encode()
    new = "".join(
        f"line{i}X\n" if i in (10, 30) else f"line{i}\n" for i in range(50)
    ).encode()
    return file_diff(name, old, new)[0]


class MixedReviewDiff(unittest.TestCase):
    def test_notices_keep_order_without_changing_text_compaction(self):
        added = file_diff('a " changed: ☀\n', None, b"\0")[0]
        changed = file_diff("b", b"abc", b"\xff")[0]
        removed = file_diff("c", b"\0", None)[0]
        text = text_hunk("f.txt")
        short, fmt = review_diff(text, False)
        self.assertEqual(fmt, "compact")
        self.assertIn("@@ -8,7 +8,7 @@", short)
        tiny = file_diff("d", b"a\n", b"b\n")[0]
        for tail, label in [("", "compact"), (tiny, "mixed")]:
            with self.subTest(label=label):
                recorded = added + text + changed + tail + removed
                display = added + short + changed + tail + removed
                self.assertEqual(review_diff(recorded, False), (display, label))
                self.assertEqual(
                    review_diff(recorded, True), (recorded, "recorded_truncated")
                )
        for recorded in (changed, changed + tiny):
            self.assertEqual(review_diff(recorded, False), (recorded, "recorded"))

    def test_notice_does_not_reset_matching_budget(self):
        first, second = text_hunk("a"), text_hunk("b")
        notice = file_diff("bin", None, b"\0")[0]
        short, _ = review_diff(first, False)
        # Each recorded text hunk spans 27 lines on each side.
        with patch("harness_lab.observatory.diff.MATCH_PAIRS_PER_PREVIEW", 27**2):
            self.assertEqual(
                review_diff(first + notice + second, False),
                (short + notice + second, "mixed"),
            )

    def test_malformed_or_misplaced_notice_keeps_entire_recording(self):
        text = text_hunk("a")
        notice = file_diff("bin", None, b"\0")[0]
        for tail in (
            'Binary file "bin" changed: {}\n',
            notice.replace('"bin"', "unquoted"),
            notice.replace('"bytes": 1', '"bytes": -1'),
            notice.replace('"sha256": "', '"sha256": "x'),
            notice[:-3] + "\n",
            "--- before/b\n+++ after/b\n@@ -1 +1 @@\n" + notice,
        ):
            with self.subTest(tail=tail):
                recorded = text + tail
                self.assertEqual(review_diff(recorded, False), (recorded, "recorded"))


if __name__ == "__main__":
    unittest.main()
