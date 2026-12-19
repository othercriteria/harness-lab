"""Receiver check for the original #404 renderer. Run only in Verifier."""

import sys

sys.path.insert(0, "/workspace")
from harness_lab.evidence.assignment_view import render  # noqa: E402

step = dict(
    purpose="check\nsecond line",
    state="closed",
    parent=None,
    job_id="a" * 32,
    input="b" * 64,
    artifact="c" * 64,
    dispatch_seconds=0,
    reserved_seconds=120,
    advice="take",
    review="rejected",
    checks=[dict(name="case\x1b[31m", passed=None)],
    private="EXCLUDED",
)
output = render(
    dict(
        objective="receiver\u202e",
        disposition=None,
        dispatch_seconds=0,
        reserved_seconds=120,
        remaining_seconds=None,
        steps=[step],
        integrations=[],
    )
)
if not (
    output.isascii()
    and all(c == "\n" or c.isprintable() for c in output)
    and "EXCLUDED" not in output
    and "check\nsecond line" not in output
    and all(s in output for s in ("take", "rejected", "unknown", "0.00"))
):
    sys.exit(10)
