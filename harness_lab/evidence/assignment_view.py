"""Compact terminal view of a validated assignment report. No I/O or mutation."""

import json


def _text(value):
    return "unknown" if value is None else json.dumps(value, ensure_ascii=True)


def _seconds(value):
    return "unknown" if value is None else f"{value:.2f} s"


def _short(value):
    return _text(value[:12] if value is not None else None)


def _outcome(value):
    return "unknown" if value is None else ("pass" if value else "fail")


def render(report):
    lines = [
        f"Objective  {_text(report['objective'])}",
        f"Receiver decision  {_text(report['disposition'])}",
        f"Dispatch {_seconds(report['dispatch_seconds'])}  "
        f"Reserved {_seconds(report['reserved_seconds'])}  "
        f"Remaining {_seconds(report['remaining_seconds'])}",
    ]
    for step in report["steps"]:
        lines.append(f"\n{_text(step['purpose'])}  [{_text(step['state'])}]")
        lines.append(
            f"  Job {_short(step['job_id'])}  Snapshot {_short(step['input'])}  "
            f"Artifact {_short(step['artifact'])}"
        )
        if step["parent"] is not None:
            lines.append(f"  Parent {_short(step['parent'])}")
        if step.get("subject"):
            lines.append(
                f"  Subject artifact {_short(step['subject']['artifact_sha256'])}"
            )
        lines.append(
            f"  Dispatch {_seconds(step['dispatch_seconds'])}  "
            f"Reserved {_seconds(step['reserved_seconds'])}"
        )
        for check in step["checks"]:
            lines.append(
                f"  Verifier {_text(check['name'])}  {_outcome(check['passed'])}"
            )
        if step["advice"] is not None:
            lines.append(f"  Local advice  {_text(step['advice'])}")
        lines.append(f"  Receiver review  {_text(step['review'])}")
        if step.get("reviewed_artifact") not in (None, step["artifact"]):
            lines.append(f"  Reviewed artifact {_short(step['reviewed_artifact'])}")
    for item in report["integrations"]:
        label = "Applied" if item.get("applied") else "Integration"
        lines.append(
            f"\n{label} {_text(item['name'])}  {_outcome(item['passed'])}  "
            f"Sandbox {_seconds(item['sandbox_seconds'])}  Files {_text(item['files'])}"
        )
    return "\n".join(lines)
