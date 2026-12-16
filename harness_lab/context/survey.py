"""Detect repeated tool output at completed context boundaries, without scoring progress."""

import hashlib

WINDOW = 8
MIN_SPAN_BYTES = 128
MAX_FINGERPRINTS = 32768
MIN_OVERLAP_BYTES = 8192


def compare(outputs, previous):
    """Count each covered byte once per observation, never across output boundaries."""
    current = set()
    total = matched = 0
    for data in outputs:
        total += len(data)
        lines = data.splitlines(keepends=True)
        start = end = covered = 0
        for i, line in enumerate(lines):
            end += len(line)
            if i < WINDOW - 1:
                continue
            if end - start >= MIN_SPAN_BYTES:
                key = hashlib.sha256(data[start:end]).digest()
                if len(current) < MAX_FINGERPRINTS:
                    current.add(key)
                if key in previous:
                    matched += end - max(covered, start)
                    covered = end
            start += len(lines[i - WINDOW + 1])
    return current, total, matched


class Survey:
    """One advisory per attempt after two consecutive high-overlap resets."""

    def __init__(self):
        self.cursor = 0
        self.previous = set()
        self.streak = 0
        self.sent = False
        self.tree = None

    def boundary(self, history, facts):
        if self.sent:
            return None
        start = self.cursor
        self.cursor = len(history.records)
        tree = facts.get("current_tree_sha256")
        if facts.get("file_comparison") != "captured" or facts.get("starter_job"):
            tree = None
        if not tree or tree != self.tree:
            self.previous.clear()
            self.streak = 0
        self.tree = tree
        if not tree:
            return None
        outputs = (
            (history.root / f"o{i:04d}.txt").read_bytes()
            for i in range(start + 1, self.cursor + 1)
        )
        self.previous, total, matched = compare(outputs, self.previous)
        repeated = matched >= MIN_OVERLAP_BYTES and matched * 2 >= total
        self.streak = self.streak + 1 if repeated else 0
        self.sent = self.streak >= 2
        if self.sent:
            self.previous.clear()
        return {
            "output_bytes": total,
            "previous_context_overlap_bytes": matched,
            "consecutive_matches": self.streak,
            "advised": self.sent,
        }


def advice(report):
    return (
        "At each of the last two resets, at least half the tool output bytes matched"
        f" text from the preceding context ({report['previous_context_overlap_bytes']}"
        f" of {report['output_bytes']} bytes most recently). The recorded workspace"
        " file snapshots matched across these three contexts. Earlier output may no longer be visible."
        " Consider one small implementation step or a test that distinguishes two"
        " possibilities. Reread specific material as needed."
    )
