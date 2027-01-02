"""Replay Tabreport's public discovery command in a disposable Worker sandbox."""

import re

from harness_lab.runtime.control import deadline

COMMAND = "python -m unittest discover -s tests"
# The public suite has no skips or expected failures. Discount both when
# counting added tests. This is a smoke check, not a trusted coverage score.
SUMMARY = re.compile(
    r"^Ran (\d+) tests? in [\d.]+s\n\nOK(?: \(([^\n]*)\))?\s*\Z", re.MULTILINE
)


def check(runtime, workspace, public, count, output, remaining):
    with deadline(remaining):
        changed = []
        for path in sorted((public / "tests").glob("test_*.py")):
            delivered = workspace / "tests" / path.name
            if not delivered.is_file() or delivered.read_bytes() != path.read_bytes():
                changed.append(path.name)
        # Tool mode copies /input to tmpfs, retains any public test library
        # and gets no /evaluation mount. Never import the resulting export.
        result, _ = runtime.sandbox(
            workspace,
            {
                "mode": "tool",
                "name": "execute",
                "arguments": {"command": COMMAND},
                "timeout": min(5, remaining),
            },
            output / "test-delivery",
        )
    receipt = {
        "command": COMMAND,
        "supplied_tests": count,
        "changed_supplied_files": changed,
        "returncode": result["returncode"],
        "stopped_by": result["stopped_by"],
        "wall_seconds": result["wall_seconds"],
    }
    if not result["ok"]:
        return dict(
            receipt,
            passed=False,
            status="discovery_failed",
            stderr_tail=result["stderr"][-1000:],
        )
    match = SUMMARY.search(result["stderr"])
    if not match:
        return dict(
            receipt,
            passed=None,
            status="unavailable",
            error="No recognizable unittest result",
        )
    ran = int(match[1])
    ignored = sum(
        map(int, re.findall(r"(?:skipped|expected failures)=(\d+)", match[2] or ""))
    )
    receipt.update(tests_run=ran, ignored=ignored)
    if changed or ran < count:
        return dict(receipt, passed=False, status="supplied_suite_changed")
    if ran - ignored <= count:
        return dict(receipt, passed=False, status="no_added_pass")
    return dict(receipt, passed=True, status="passed")
