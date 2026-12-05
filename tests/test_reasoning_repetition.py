"""Chunk and resource boundaries for native reasoning repetition detection."""

import tracemalloc
import unittest

from harness_lab.inference.repetition import ReasoningRepetition


class RepetitionTests(unittest.TestCase):
    def test_combined_windows_choose_first_hit_and_leave_legacy_replay_intact(self):
        phrase = " compare the prior result again"
        inline_text = phrase * 250
        paragraphs = ("é" * 300 + "\n\n") * 20
        self.assertIsNone(ReasoningRepetition().feed(inline_text))
        for text, kind in (
            (inline_text + "\n\n" + paragraphs, "inline"),
            (paragraphs + inline_text, "paragraph"),
        ):
            full = ReasoningRepetition(inline=True)
            hit = full.feed(text)
            self.assertEqual(hit.get("kind", "paragraph"), kind)
            self.assertIsNone(full.feed(text))
            split = ReasoningRepetition(inline=True)
            stream_hit = next(
                value
                for pos in range(0, len(text), 7)
                if (value := split.feed(text[pos : pos + 7]))
            )
            self.assertEqual(stream_hit, hit)

    def test_earliest_utf8_position_is_independent_of_fragmentation(self):
        cycle = "".join(f"{i:02d}: " + "é" * 63 + "\n\n" for i in range(16))
        preface = "🧪\n\n"
        text = preface + cycle * 8
        # A full 16-paragraph cycle is 2,112 bytes. Six copies exceed 8,192.
        expected = {
            "period_paragraphs": 16,
            "copies": 6,
            "block_bytes": len(cycle.encode()),
            "reasoning_position_bytes": len((preface + cycle * 6).encode()),
        }
        self.assertIsNone(ReasoningRepetition(12).feed(text))
        for width in (1, 2, 3, 31, 4095, 4096, len(text)):
            detector = ReasoningRepetition()
            hits = []
            for start in range(0, len(text), width):
                hit = detector.feed(text[start : start + width])
                if hit:
                    hits.append(hit)
            self.assertEqual(hits, [expected], width)
            self.assertIsNone(detector.feed(text))

    def test_three_copy_rule_preserves_byte_floor_and_default(self):
        for block_size, expected in [(3000, 3), (2048, 4)]:
            block = "x" * (block_size - 2) + "\n\n"
            refined = ReasoningRepetition(min_copies=3)
            original = ReasoningRepetition()
            for _ in range(expected - 1):
                self.assertIsNone(refined.feed(block))
            self.assertEqual(refined.feed(block)["copies"], expected)
            self.assertIsNone(original.feed(block * expected))
        with self.assertRaises(ValueError):
            ReasoningRepetition(min_copies=1)

    def test_thresholds_and_incomplete_delimiters(self):
        detector = ReasoningRepetition(1)
        unit = "x" * 1022 + "\n\n"
        self.assertIsNone(detector.feed(unit * 7 + unit[:-1]))
        self.assertIsNone(detector.feed(""))
        self.assertEqual(detector.feed("\n")["reasoning_position_bytes"], 8192)
        self.assertIsNone(ReasoningRepetition(1).feed(("a" * 253 + "\n\n") * 100))
        self.assertIsNone(ReasoningRepetition().feed((" " * 2048 + "\n\n") * 10))
        # Neither a blank unit nor an unfinished paragraph advances its streak.
        self.assertIsNone(ReasoningRepetition(1).feed((unit * 5 + "\n\n") * 2))

    def test_boundaries_across_internal_segments_and_multibyte_content(self):
        prefix = "P" * 4095 + "\n\n"
        repeated = "👋" * 400 + "\n\n"
        hit = ReasoningRepetition().feed(prefix + repeated * 7)
        self.assertEqual(
            hit["reasoning_position_bytes"], len((prefix + repeated * 6).encode())
        )

    def test_large_paragraph_does_not_accumulate_in_detector(self):
        # Allocate caller-owned input before counting the detector's allocations.
        huge = "🧪" * (1 << 20)
        detector = ReasoningRepetition()
        tracemalloc.start()
        try:
            self.assertIsNone(detector.feed(huge))
            retained, peak = tracemalloc.get_traced_memory()
            self.assertLess(retained, 64 << 10)
            self.assertLess(peak, 128 << 10)
        finally:
            tracemalloc.stop()
        self.assertIsNone(detector.feed("\n\n"))
        tiny = "plain" * 320 + "\n\n"
        self.assertEqual(
            detector.feed(tiny * 6)["reasoning_position_bytes"],
            len(huge.encode()) + 2 + len(tiny) * 6,
        )

    def test_longer_than_configured_period_and_nonoverlapping_blank_lines(self):
        cycle = "".join(f"{i:02d}:" + "a" * 140 + "\n\n" for i in range(33))
        self.assertIsNone(ReasoningRepetition().feed(cycle * 7))
        self.assertEqual(
            ReasoningRepetition(33).feed(cycle * 6)["period_paragraphs"], 33
        )
        # A third newline starts the next unit and is part of its identity.
        unit = "\n" + "r" * 1500 + "\n\n"
        text = "heading\n\n" + unit * 6
        self.assertEqual(
            ReasoningRepetition().feed(text)["reasoning_position_bytes"],
            len(text.encode()),
        )

    def test_positive_integer_window(self):
        for bad in (0, -1, 1.5, True):
            with self.assertRaises(ValueError):
                ReasoningRepetition(bad)
