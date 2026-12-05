"""Incremental detection of consecutive repeated paragraphs in model reasoning."""

import hashlib
from collections import deque


class ReasoningRepetition:
    """Emit one hit. Positions count UTF-8 bytes through the qualifying repeat."""

    def __init__(self, max_paragraphs=32, *, inline=False, min_copies=6):
        if type(max_paragraphs) is not int or max_paragraphs < 1:
            raise ValueError("Maximum paragraph period must be a positive integer")
        if type(min_copies) is not int or min_copies < 2:
            raise ValueError("At least two complete paragraph copies are required")
        self._min_copies = min_copies
        self._inline = None
        if inline:
            from harness_lab.inference.inline_repetition import (
                InlineReasoningRepetition,
            )

            self._inline = InlineReasoningRepetition()
        self._previous = deque(maxlen=max_paragraphs)
        self._matches = [0] * (max_paragraphs + 1)
        self._digest = hashlib.sha256()
        self._size = 0
        self._nonblank = False
        self._position = 0
        self._trailing_lf = False
        self._triggered = False

    def _append(self, text):
        data = text.encode("utf-8")
        self._digest.update(data)
        self._size += len(data)
        self._nonblank = self._nonblank or bool(data.strip())

    def _end_paragraph(self):
        current = (self._size, self._digest.digest())
        self._position += self._size
        block_bytes = self._size
        for period, older in enumerate(reversed(self._previous), 1):
            if self._nonblank and current == older:
                self._matches[period] += 1
            else:
                self._matches[period] = 0
            copies = 1 + self._matches[period] // period
            if (
                copies >= self._min_copies
                and block_bytes >= 256
                and copies * block_bytes >= 8192
            ):
                self._triggered = True
                return {
                    "period_paragraphs": period,
                    "copies": copies,
                    "block_bytes": block_bytes,
                    "reasoning_position_bytes": self._position,
                }
            block_bytes += older[0]
        self._previous.append(current)
        self._digest = hashlib.sha256()
        self._size = 0
        self._nonblank = False
        self._trailing_lf = False
        return None

    def feed(self, text: str) -> dict | None:
        if self._triggered:
            return None
        paragraph = self._paragraphs(text)
        if self._inline is None:
            return paragraph
        inline = self._inline.feed(text)
        if inline and (
            paragraph is None
            or inline["reasoning_position_bytes"]
            < paragraph["reasoning_position_bytes"]
        ):
            self._triggered = True
            return inline
        return paragraph

    def _paragraphs(self, text):
        # Keep temporary encoding storage bounded even for a single huge delta.
        for offset in range(0, len(text), 4096):
            chunk = text[offset : offset + 4096]
            start = 0
            if self._trailing_lf and chunk.startswith("\n"):
                self._append("\n")
                if hit := self._end_paragraph():
                    return hit
                start = 1
            while start < len(chunk):
                end = chunk.find("\n\n", start)
                if end < 0:
                    self._append(chunk[start:])
                    self._trailing_lf = chunk.endswith("\n")
                    break
                self._append(chunk[start : end + 2])
                if hit := self._end_paragraph():
                    return hit
                start = end + 2
        return None
