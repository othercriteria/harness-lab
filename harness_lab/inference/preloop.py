"""Retain one copy of an interrupted reasoning cycle in Inkling's native history."""

import hashlib
import json

from harness_lab.runtime.control import DeadlineExceeded

REPLY_FLOOR = 1024
SUFFIX_BYTES = 4096


class ContextRequestTooLarge(DeadlineExceeded):
    """A local byte limit while measuring a candidate, distinct from wall time."""


class MissingHistoricalThinking(ValueError):
    """The actual native rendering omitted the expected historical thinking turn."""


class PreloopRecovery:
    def __init__(self, receipt, reasoning, detection):
        end = detection["reasoning_position_bytes"]
        block = detection["block_bytes"]
        copies = detection["copies"]
        first_end = end - (copies - 1) * block
        onset = first_end - block
        raw = reasoning.encode("utf-8")
        if not (
            copies >= 2 and block > 0 and 0 <= onset < first_end <= end <= len(raw)
        ):
            raise ValueError("Invalid detected reasoning byte interval")
        self.receipt = receipt
        self.raw = raw[:first_end]
        self.onset = onset
        self.first_end = first_end
        self.copies = copies
        self.trigger = end
        self.sha256 = hashlib.sha256(self.raw).hexdigest()
        self.message = None

    def notice(self):
        return (
            f"The cycle began at UTF-8 byte {self.onset} of your previous "
            f"reasoning. The detected passage repeated {self.copies} times. "
            "If this notice follows historical thinking, it is your unverified scratch work. "
            "Otherwise the excerpt was omitted. "
            "Check its claims against workspace evidence. Avoid repeating this passage. "
        )

    def marker_index(self, messages):
        return next(
            (
                i
                for i, m in enumerate(messages)
                if m.get("extra", {}).get("repetition_receipt") == self.receipt
            ),
            None,
        )

    def project(self, messages):
        index = self.marker_index(messages)
        if self.message is None or index is None:
            return messages
        return [*messages[:index], self.message, *messages[index:]]

    def candidate(self, start):
        # Choose a complete UTF-8 suffix. Both detector offsets already fall on code point boundaries.
        while start < self.first_end and self.raw[start] & 0xC0 == 0x80:
            start += 1
        heading = (
            "Historical working notes from the interrupted response (unverified).\n"
        )
        if start:
            heading += f"[{start} earlier UTF-8 bytes omitted for context.]\n"

        # '<|' begins every control token in the admitted Inkling vocabulary.
        # Preserve ordinary code and show potential native framing as literal text.
        def quote(data):
            return data.decode("utf-8").replace("<|", r"\u003c|")

        lead = quote(self.raw[start : self.onset])
        repeated = quote(self.raw[max(start, self.onset) :])
        label = (
            "[The repeated passage began here. The first copy follows.]"
            if start <= self.onset
            else "[Retained tail of the first repeated copy. Its beginning was omitted.]"
        )
        thinking = heading + lead + "\n" + label + "\n" + repeated
        return start, {
            "role": "assistant",
            "content": "",
            "reasoning_content": thinking,
        }

    def fit(self, payload, messages, report, max_bytes, count):
        """Test full prefix once, then at most one bounded suffix on the real template."""
        index = self.marker_index(messages)
        evidence = {
            "source_receipt": self.receipt,
            "trigger_byte": self.trigger,
            "loop_start_byte": self.onset,
            "first_copy_end_byte": self.first_end,
            "source_prefix_sha256": self.sha256,
            "copies": self.copies,
            "probes": [],
            "status": "omitted",
        }
        floor = min(REPLY_FLOOR, payload["max_tokens"])
        spare = report["available_completion_tokens"] - floor
        evidence["minimum_reply_tokens"] = floor
        if index is None or spare <= 0:
            evidence["reason"] = (
                "marker outside active context or insufficient headroom"
            )
            return payload, evidence
        # Bound a suffix in source bytes even for unusual tokenization. The exact
        # renderer/tokenizer below remains authoritative for both candidates.
        n = min(SUFFIX_BYTES, self.first_end // 2, max(0, spare - 128))
        starts = [0]
        if 0 < n < self.first_end:
            starts.append(self.first_end - n)
        for requested in starts:
            start, message = self.candidate(requested)
            probe = {"start_byte": start}
            evidence["probes"].append(probe)
            wire = payload["messages"].copy()
            wire.insert(index, message)
            attempt = dict(payload, messages=wire)
            if len(json.dumps(attempt).encode()) > max_bytes:
                probe["reason"] = "wire byte cap"
                continue
            native = (
                "<|message_model|><|content_thinking|>"
                + message["reasoning_content"]
                + "<|end_message|><|content_model_end_sampling|><|message_user|><|content_text|>"
                + messages[index]["content"]
                + "<|end_message|>"
            )
            try:
                size = count(
                    attempt,
                    "preloop-suffix" if start else "preloop-full",
                    required_render=native,
                )
            except ContextRequestTooLarge:
                probe["reason"] = "measurement byte cap"
                continue
            except MissingHistoricalThinking:
                evidence["reason"] = "native history missing from rendered prompt"
                break
            headroom = report["capacity_tokens"] - report["safety_tokens"] - size
            probe.update(input_tokens=size, available_completion_tokens=headroom)
            if headroom < floor:
                probe["reason"] = "insufficient reply allowance"
                continue
            self.message = message
            attempt["max_tokens"] = min(report["requested_completion_tokens"], headroom)
            report.update(
                input_tokens_after=size,
                available_completion_tokens=headroom,
                effective_completion_tokens=attempt["max_tokens"],
            )
            evidence.update(
                status="suffix" if start else "full",
                start_byte=start,
                retained_bytes=self.first_end - start,
            )
            return attempt, evidence
        return payload, evidence
