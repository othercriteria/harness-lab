"""Check the fingerprint counter against an independent byte-position oracle."""

import unittest
from importlib import import_module

survey = import_module("examples.harbor-terminus.replay_surveys")


def spans(data):
    lines = data.splitlines(keepends=True)
    for i in range(len(lines) - 7):
        block = b"".join(lines[i : i + 8])
        if len(block) >= 128:
            yield len(b"".join(lines[:i])), block


def oracle(windows, limit):
    past = []
    for window in windows:
        previous = past[-1] if past else []
        history = list(dict.fromkeys(key for keys in reversed(past) for key in keys))
        adjacent = set()
        historical = set()
        current = []
        for i, data in enumerate(window):
            for start, block in spans(data):
                covered = {(i, pos) for pos in range(start, start + len(block))}
                if block in previous[:limit]:
                    adjacent.update(covered)
                if block in history[:limit]:
                    historical.update(covered)
                current.append(block)
        yield {
            "output_bytes": sum(map(len, window)),
            "previous_context_overlap_bytes": len(adjacent),
            "history_overlap_bytes": len(historical),
            "older_only_bytes": len(historical - adjacent),
            "previous_complete": len(previous) <= limit,
            "history_complete": len(history) <= limit,
        }
        past.append(list(dict.fromkeys(current)))


class WindowOverlapTests(unittest.TestCase):
    def test_recent_and_older_spans_can_partly_overlap(self):
        lines = [((str(i) + "λ" * 9) + "\n").encode() for i in range(10)]
        a, b = b"".join(lines[:8]), b"".join(lines[1:9])
        windows = [
            [a, a],
            [b],
            [a, b"".join(lines), a],
            [],
            [a[:80], a[80:]],
            [a, a],
            [b"0123456789abcd\n" * 8],
        ]
        for limit in (1, 2, 32):
            with self.subTest(limit=limit):
                rows = list(survey.compare_windows(map(iter, windows), limit=limit))
                self.assertEqual(rows, list(oracle(windows, limit)))
        self.assertEqual(rows[2]["older_only_bytes"], 2 * len(a) + len(lines[0]))
        self.assertEqual(rows[4]["history_overlap_bytes"], 0)
        self.assertEqual(rows[5]["older_only_bytes"], 2 * len(a))

    def test_history_loss_does_not_poison_later_adjacent_comparisons(self):
        a = b"A" * 15 + b"\n"
        b = b"B" * 15 + b"\n"
        windows = [[a * 8, b * 8], [a * 8], [a * 8]]
        rows = list(survey.compare_windows(windows, limit=1))
        self.assertEqual(rows, list(oracle(windows, 1)))
        self.assertFalse(rows[1]["previous_complete"])
        self.assertTrue(rows[2]["previous_complete"])
        self.assertFalse(rows[2]["history_complete"])
        self.assertEqual(rows[2]["previous_context_overlap_bytes"], 128)

    def test_return_after_unrelated_window_and_empty_input(self):
        a = b"a" * 32 + b"\n"
        b = b"b" * 32 + b"\n"
        self.assertEqual(list(survey.compare_windows([])), [])
        windows = [[a * 8], [b * 8], [a * 8]]
        for limit in (1, 2):
            self.assertEqual(
                list(survey.compare_windows(windows, limit=limit)),
                list(oracle(windows, limit)),
            )
        self.assertEqual(
            list(survey.compare_windows(windows))[-1]["older_only_bytes"], 264
        )
        for limit in (True, 0, -1, 1.5):
            with self.assertRaises(ValueError):
                list(survey.compare_windows([], limit=limit))
