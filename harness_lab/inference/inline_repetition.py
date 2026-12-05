"""Find long runs of a short, exactly repeated phrase in streamed reasoning."""

from itertools import groupby

CHECKPOINT_CHARS = 64
HISTORY_BYTES = 4608
MIN_PERIOD_BYTES = 16
MAX_PERIOD_BYTES = 128
MIN_COPIES = 32
MIN_REPEAT_BYTES = 4096


def _is_phrase(block):
    text = block.decode("utf-8")
    if len(("x" + text + "x").splitlines()) != 1:
        return False
    for i, char in enumerate(text):
        if char.isspace():
            # The periodic unit is rotated to a word boundary for this lexical
            # test only. The reported offsets still refer to the unaltered text.
            text = text[i:] + text[:i]
            break
    else:
        return False
    words = set()
    for alphabetic, letters in groupby(text, key=str.isalpha):
        if alphabetic:
            word = "".join(letters)
            if len(word) >= 2:
                words.add(word.casefold())
    return len(words) >= 3


class InlineReasoningRepetition:
    """Emit one hit at a fixed Unicode checkpoint, with complete UTF-8 byte spans."""

    def __init__(self):
        self._history = bytearray()
        self._until_checkpoint = CHECKPOINT_CHARS
        self._position = 0
        self._triggered = False

    def _check(self):
        history = self._history
        end = len(history)
        if end < MIN_REPEAT_BYTES:
            return None

        # Every true period repeats the last anchor. Search the small period
        # range in C before comparing any candidate against the full suffix.
        anchor_start = end - MIN_PERIOD_BYTES
        anchor = history[anchor_start:]
        start = anchor_start - MAX_PERIOD_BYTES
        stop = end - 1
        while (match := history.rfind(anchor, start, stop)) >= 0:
            period = anchor_start - match
            stop = match + len(anchor) - 1  # include overlapping earlier matches
            needed = max(MIN_COPIES, (MIN_REPEAT_BYTES + period - 1) // period)
            block = history[-period:]
            if not history.endswith(block * needed):
                continue
            # The first fully verified period is primitive: any shorter period
            # dividing this block was also an earlier anchor candidate.
            if period < MIN_PERIOD_BYTES or not _is_phrase(block):
                return None
            copies = needed
            while history.endswith(block, 0, end - copies * period):
                copies += 1
            return {
                "kind": "inline",
                "copies": copies,
                "block_bytes": period,
                "reasoning_position_bytes": self._position,
            }
        return None

    def feed(self, text: str) -> dict | None:
        if self._triggered:
            return None
        start = 0
        while start < len(text):
            end = min(len(text), start + self._until_checkpoint)
            data = text[start:end].encode("utf-8")
            self._position += len(data)
            self._history.extend(data)
            if len(self._history) > HISTORY_BYTES:
                del self._history[:-HISTORY_BYTES]
            self._until_checkpoint -= end - start
            start = end
            if self._until_checkpoint == 0:
                self._until_checkpoint = CHECKPOINT_CHARS
                if hit := self._check():
                    self._triggered = True
                    return hit
        return None
