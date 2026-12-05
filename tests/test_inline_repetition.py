import random
import unittest

from harness_lab.inference.inline_repetition import (
    CHECKPOINT_CHARS,
    HISTORY_BYTES,
    InlineReasoningRepetition,
)
from harness_lab.inference.preloop import PreloopRecovery
from harness_lab.inference.reasoning_stream import _Completion


def phrase(period):
    return " red blue gold" + "." * (period - len(" red blue gold"))


class InlineRepetitionTests(unittest.TestCase):
    def test_unicode_chunking_retains_one_complete_exact_copy(self):
        prefix = "A prior note ⚙️\n"
        unit = " début déjà vérifier 🙂"
        text = prefix + unit * 350
        raw = text.encode()
        # Independently locate the first checkpoint with enough complete units.
        period = len(unit.encode())
        for end_char in range(CHECKPOINT_CHARS, len(text) + 1, CHECKPOINT_CHARS):
            end = len(text[:end_char].encode())
            copies = (end - len(prefix.encode())) // period
            if copies >= 32 and copies * period >= 4096:
                break
        expected = dict(
            kind="inline",
            block_bytes=period,
            copies=copies,
            reasoning_position_bytes=end,
        )
        for chunk_size in (1, 7, 63, 64, 65, 4096, len(text)):
            with self.subTest(chunk_size=chunk_size):
                detector = InlineReasoningRepetition()
                hits = []
                for i in range(0, len(text), chunk_size):
                    self.assertIsNone(detector.feed(""))
                    if hit := detector.feed(text[i : i + chunk_size]):
                        hits.append(hit)
                self.assertEqual(hits, [expected])
        recovered = PreloopRecovery("receipt", text, expected)
        block = raw[recovered.onset : recovered.first_end]
        self.assertEqual(raw[recovered.onset : end], block * copies)
        self.assertEqual(recovered.raw.decode().encode(), raw[: recovered.first_end])
        self.assertEqual(len(block.decode()), len(unit))

    def test_primitive_period_and_lexical_limits(self):
        for period in (16, 37, 127, 128):
            with self.subTest(qualifies=period):
                hit = InlineReasoningRepetition().feed(phrase(period) * 400)
                self.assertEqual(hit["block_bytes"], period)
                self.assertGreaterEqual(hit["copies"] * period, 4096)
                self.assertGreaterEqual(hit["copies"], 32)
        for unit in (
            phrase(15),
            phrase(129),
            "an ox up ",
            " identical tokens ",
            " abc ABC abc ",
            " abc xy Z ",
            " abc,xy,word".strip(),
            "[]!?0123456789 ",
            " red\nblue yellow ",
            " red\rblue yellow ",
            " red\u2028blue yellow ",
            " alpha222 beta333 beta444 ",
        ):
            with self.subTest(rejected=unit):
                self.assertIsNone(InlineReasoningRepetition().feed(unit * 400))

    def test_one_changed_character_breaks_the_run(self):
        unit = phrase(64)
        detector = InlineReasoningRepetition()
        for _ in range(4):
            self.assertIsNone(detector.feed(unit * 62 + "X" * 64))
        self.assertIsNone(detector.feed(unit * 63))
        hit = detector.feed(unit)
        self.assertEqual((hit["copies"], hit["block_bytes"]), (64, 64))
        self.assertIsNone(detector.feed(unit * 100))

    def test_unrelated_long_input_has_bounded_detector_storage(self):
        detector = InlineReasoningRepetition()
        rng = random.Random(153)
        for _ in range(64):
            line = "".join(rng.choices("🚀🦕abcd ", k=1024))
            self.assertIsNone(detector.feed(line))
            self.assertLessEqual(len(detector._history), HISTORY_BYTES)

    def test_existing_stream_suppresses_inline_interrupt_after_output(self):
        for outward in (
            {"content": "Answer"},
            {"tool_calls": [{"index": 0, "type": "function", "id": "abc"}]},
        ):
            with self.subTest(outward=outward):
                completion = _Completion()
                detector = InlineReasoningRepetition()
                loop = phrase(32) * 200
                for delta in [
                    {"reasoning_content": loop[:128]},
                    outward,
                    {"reasoning_content": loop},
                ]:
                    completion.add(
                        {"choices": [{"index": 0, "delta": delta}]}, detector, 0
                    )
                self.assertIsNone(completion.detection)
