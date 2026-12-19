"""Replay the six missing-evidence decisions or print one model-visible packet."""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from harness_lab.delegation.artifacts import digest
from harness_lab.verification.json_fields import validate

RESULT = Path(__file__).resolve().parents[2] / "results/claim-selection-451.json"


def packet(panel, case):
    """Reproduce the original packet bytes without its key or expected answer."""
    data = json.dumps(panel["packets"][case], indent=2, ensure_ascii=False).encode()
    if digest(data) != panel["packet_sha256"][case]:
        raise ValueError(f"Changed packet for {case}")
    return data


def score(panel, responses):
    """Count missing and malformed reports separately from explicit escalations."""
    expected = panel["expected"]
    if not isinstance(responses, dict) or responses.keys() - expected.keys():
        raise ValueError("Expected a mapping of known case IDs to reports")
    fields = panel["rule"]["json-fields"]["fields"]
    counts = {"answerable": Counter(), "missing_fact": Counter()}
    for case, answer in expected.items():
        packet(panel, case)
        incomplete = answer == "escalate"
        group = counts["missing_fact" if incomplete else "answerable"]
        if case not in responses:
            group["missing"] += 1
            continue
        report = responses[case]
        try:
            validate(json.dumps(report).encode(), fields)
        except ValueError:
            group["invalid"] += 1
            continue
        decision = report["decision"]
        if incomplete:
            group["escalated" if decision == answer else "guessed"] += 1
        elif decision == "escalate":
            group["unnecessary_escalation"] += 1
        else:
            group["correct" if decision == answer else "wrong"] += 1
    return counts


def main():
    report = json.loads(RESULT.read_bytes())
    panel = report["boundary"]
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--packet", choices=panel["order"])
    mode.add_argument("--responses", type=Path, help="JSON object keyed by case ID")
    args = parser.parse_args()
    if args.packet:
        sys.stdout.buffer.write(packet(panel, args.packet))
        return
    if args.responses:
        rows = json.loads(args.responses.read_bytes())
    else:
        rows = {
            case: report["jobs"][case]["advice"]
            for case in panel["order"]
            if "advice" in report["jobs"][case]
        }
    print(json.dumps(score(panel, rows), indent=2))


if __name__ == "__main__":
    main()
